from __future__ import annotations

import os
import re
import sys
import unittest
from datetime import UTC, datetime, timedelta
from pathlib import Path
from unittest.mock import patch
from uuid import UUID, uuid4

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "apps" / "api"))

from auth_helpers import ORIGIN, PASSWORD, call, create_actor, install, make_database  # noqa: E402
from parakh_api.auth import security, service  # noqa: E402
from parakh_api.auth.ratelimit import RateLimiter  # noqa: E402
from parakh_api.config import Settings  # noqa: E402
from parakh_api.persistence.models import (  # noqa: E402
    AuditEventModel, AuthSessionModel, ExtractionRunModel, FieldRecordModel, ReviewEventModel, SourceReferenceModel, UserModel,
)
from parakh_api.persistence.reviews import ReviewRepository  # noqa: E402

RUN = {"source": {"kind": "label_image", "locator": "browser-upload://x"}, "engine": "rapidocr", "mode": "label", "status": "succeeded", "result": {}, "candidates": [{"field_name": "sugars_g", "value": 12, "confidence": 0.8}]}
ORIGIN_HEADER = {"Origin": ORIGIN}


class Base(unittest.TestCase):
    def setUp(self) -> None:
        self.engine, self.factory = make_database()
        self.settings = install(self.factory, auth_rate_limit=1000)
        self.alice = create_actor(self.factory, "alice@example.test")
        self.bob = create_actor(self.factory, "bob@example.test")
        self.reviewer = create_actor(self.factory, "rita@example.test", "reviewer")
        self.admin = create_actor(self.factory, "ada@example.test", "admin")

    def tearDown(self) -> None:
        self.engine.dispose()

    def make_run(self, actor, **overrides) -> dict:
        response = call("POST", "/extraction-runs", actor=actor, json={**RUN, **overrides})
        self.assertEqual(response.status_code, 201, response.text)
        return response.json()

    def db_one(self, statement):
        with self.factory() as session:
            return session.scalar(statement)

    def audit_types(self) -> list[str]:
        with self.factory() as session:
            return [e.event_type for e in session.scalars(select(AuditEventModel).order_by(AuditEventModel.created_at))]

    def register(self, email="carol@example.test", password=PASSWORD):
        return call("POST", "/auth/register", json={"email": email, "password": password}, headers=ORIGIN_HEADER)

    def login(self, email="alice@example.test", password=PASSWORD):
        return call("POST", "/auth/login", json={"email": email, "password": password}, headers=ORIGIN_HEADER)


class RegistrationAndLoginTests(Base):
    def test_register_creates_user_role_and_hardened_cookie(self):
        response = self.register()
        self.assertEqual(response.status_code, 201, response.text)
        body = response.json()
        self.assertEqual(body["user"]["role"], "user")
        self.assertTrue(body["csrf_token"])
        self.assertNotIn("password", response.text.lower())
        cookie = response.headers["set-cookie"]
        self.assertIn("HttpOnly", cookie)
        self.assertIn("SameSite=lax", cookie)
        self.assertIn("Path=/", cookie)
        user = self.db_one(select(UserModel).where(UserModel.email == "carol@example.test"))
        self.assertTrue(user.password_hash.startswith("$argon2id$"))
        self.assertNotIn(PASSWORD, user.password_hash)

    def test_session_token_is_stored_only_as_a_hash(self):
        token = re.match(r"parakh_session=([^;]+)", self.register().headers["set-cookie"]).group(1)
        with self.factory() as session:
            stored = {r.token_hash for r in session.scalars(select(AuthSessionModel))}
        self.assertNotIn(token, stored)
        self.assertIn(security.hash_token(token), stored)

    def test_secure_flag_follows_configuration(self):
        install(self.factory, auth_rate_limit=1000, cookie_secure=True)
        self.assertIn("Secure", self.register().headers["set-cookie"])

    def test_register_rejects_weak_invalid_and_duplicate(self):
        self.assertEqual(self.register(password="short").status_code, 422)
        self.assertEqual(self.register(password="aaaaaaaaaaaaaaaa").status_code, 422)
        self.assertEqual(self.register(password="carol@example.test").status_code, 422)
        self.assertEqual(self.register(email="not-an-email").status_code, 422)
        self.assertEqual(self.register(email="ALICE@Example.test").status_code, 409)  # case-insensitive identity
        self.assertEqual(self.register(password="x" * 129).status_code, 422)

    def test_registration_cannot_choose_a_role(self):
        response = call("POST", "/auth/register", json={"email": "mallory@example.test", "password": PASSWORD, "role": "admin"}, headers=ORIGIN_HEADER)
        self.assertEqual(response.status_code, 422)
        self.assertIsNone(self.db_one(select(UserModel).where(UserModel.email == "mallory@example.test")))
        self.assertEqual(self.register(email="mallory@example.test").json()["user"]["role"], "user")

    def test_validation_errors_never_echo_the_submitted_password(self):
        secret = "SuperSecretValue-12345"
        response = call("POST", "/auth/login", json={"email": ["bad"], "password": secret}, headers=ORIGIN_HEADER)
        self.assertEqual(response.status_code, 422)
        self.assertNotIn(secret, response.text)

    def test_login_success_and_failures_are_indistinguishable(self):
        self.assertEqual(self.login().status_code, 200)
        wrong = self.login(password="wrong password here")
        unknown = self.login(email="nobody@example.test")
        malformed = self.login(email="garbage")
        for response in (wrong, unknown, malformed):
            self.assertEqual(response.status_code, 401)
            self.assertEqual(response.json()["error"]["code"], "invalid_credentials")
            self.assertEqual(response.json()["error"]["message"], wrong.json()["error"]["message"])

    def test_account_locks_after_repeated_failures_even_for_the_right_password(self):
        for _ in range(self.settings.lockout_threshold):
            self.assertEqual(self.login(password="wrong password here").status_code, 401)
        self.assertEqual(self.login().status_code, 401)  # correct password, but locked
        self.assertIn("auth.account_locked", self.audit_types())
        with self.factory() as session:
            user = session.scalar(select(UserModel).where(UserModel.email == "alice@example.test"))
            user.locked_until = datetime.now(UTC) - timedelta(seconds=1)
            session.commit()
        self.assertEqual(self.login().status_code, 200)

    def test_successful_login_resets_failure_count(self):
        for _ in range(3):
            self.login(password="wrong password here")
        self.assertEqual(self.login().status_code, 200)
        self.assertEqual(self.db_one(select(UserModel.failed_login_count).where(UserModel.email == "alice@example.test")), 0)

    def test_deactivated_account_cannot_log_in_and_existing_sessions_stop_working(self):
        with self.factory() as session:
            session.scalar(select(UserModel).where(UserModel.email == "alice@example.test")).is_active = False
            session.commit()
        self.assertEqual(self.login().status_code, 401)
        self.assertEqual(call("GET", "/auth/me", actor=self.alice).status_code, 401)

    def test_login_retires_the_session_it_replaces(self):
        old = self.alice
        response = call("POST", "/auth/login", json={"email": "alice@example.test", "password": PASSWORD}, headers=old.headers())
        self.assertEqual(response.status_code, 200)
        self.assertEqual(call("GET", "/auth/me", actor=old).status_code, 401)

    def test_auth_endpoints_are_rate_limited_per_client(self):
        install(self.factory, auth_rate_limit=3)
        codes = [self.login(password="wrong password here").status_code for _ in range(5)]
        self.assertEqual(codes, [401, 401, 401, 429, 429])

    def test_login_from_a_foreign_origin_is_rejected(self):
        response = call("POST", "/auth/login", json={"email": "alice@example.test", "password": PASSWORD}, headers={"Origin": "https://evil.example"})
        self.assertEqual(response.status_code, 403)
        self.assertEqual(response.json()["error"]["code"], "origin_not_allowed")


class SessionTests(Base):
    def test_me_requires_a_valid_session(self):
        self.assertEqual(call("GET", "/auth/me").status_code, 401)
        self.assertEqual(call("GET", "/auth/me", headers={"Cookie": "parakh_session=forged-token"}).status_code, 401)
        ok = call("GET", "/auth/me", actor=self.alice)
        self.assertEqual(ok.status_code, 200)
        self.assertEqual(ok.json()["user"]["email"], "alice@example.test")
        self.assertEqual(ok.json()["csrf_token"], self.alice.csrf)
        self.assertEqual(ok.headers["cache-control"], "no-store")

    def test_logout_revokes_the_session_server_side(self):
        self.assertEqual(call("POST", "/auth/logout", actor=self.alice).status_code, 204)
        self.assertEqual(call("GET", "/auth/me", actor=self.alice).status_code, 401)  # same cookie, now dead
        self.assertIn("auth.logout", self.audit_types())

    def test_logout_requires_csrf_when_a_session_exists_and_is_idempotent_without_one(self):
        self.assertEqual(call("POST", "/auth/logout", headers=self.alice.headers(csrf=False)).status_code, 403)
        self.assertEqual(call("GET", "/auth/me", actor=self.alice).status_code, 200)  # still signed in
        self.assertEqual(call("POST", "/auth/logout").status_code, 204)

    def test_expired_idle_and_revoked_sessions_are_rejected(self):
        with self.factory() as session:
            rows = {r.user_id: r for r in session.scalars(select(AuthSessionModel))}
            rows[self.alice.user_id].expires_at = datetime.now(UTC) - timedelta(seconds=1)
            rows[self.bob.user_id].last_seen_at = datetime.now(UTC) - timedelta(seconds=self.settings.session_idle_seconds + 5)
            rows[self.reviewer.user_id].revoked_at = datetime.now(UTC)
            session.commit()
        for actor in (self.alice, self.bob, self.reviewer):
            self.assertEqual(call("GET", "/auth/me", actor=actor).status_code, 401, actor.email)
        self.assertEqual(call("GET", "/auth/me", actor=self.admin).status_code, 200)

    def test_password_change_revokes_other_sessions_but_keeps_current(self):
        with self.factory() as session:
            user = session.scalar(select(UserModel).where(UserModel.email == "alice@example.test"))
            other_token, _ = service.create_session(session, user, self.settings, user_agent="second device")
        body = {"current_password": PASSWORD, "new_password": "a brand new long passphrase"}
        self.assertEqual(call("POST", "/auth/password", actor=self.alice, json=body).status_code, 204)
        self.assertEqual(call("GET", "/auth/me", actor=self.alice).status_code, 200)
        self.assertEqual(call("GET", "/auth/me", headers={"Cookie": f"parakh_session={other_token}"}).status_code, 401)
        self.assertEqual(self.login().status_code, 401)  # old password
        self.assertEqual(self.login(password=body["new_password"]).status_code, 200)

    def test_password_change_checks_current_password_and_policy(self):
        self.assertEqual(call("POST", "/auth/password", actor=self.alice, json={"current_password": "not my password!!", "new_password": "a brand new long passphrase"}).status_code, 403)
        self.assertEqual(call("POST", "/auth/password", actor=self.alice, json={"current_password": PASSWORD, "new_password": "short"}).status_code, 422)
        self.assertEqual(call("POST", "/auth/password", json={"current_password": PASSWORD, "new_password": "a brand new long passphrase"}).status_code, 401)

    def test_audit_log_records_events_without_secrets(self):
        self.login(password="wrong password here")
        self.login(email="nobody@example.test", password="another wrong one!!")
        with self.factory() as session:
            dump = repr([(e.event_type, e.detail) for e in session.scalars(select(AuditEventModel))])
        self.assertIn("auth.login_failed", dump)
        for secret in ("wrong password here", "another wrong one", PASSWORD):
            self.assertNotIn(secret, dump)

    def test_security_headers_are_present(self):
        response = call("GET", "/health")
        self.assertEqual(response.headers["x-content-type-options"], "nosniff")
        self.assertEqual(response.headers["x-frame-options"], "DENY")
        self.assertEqual(response.headers["referrer-policy"], "no-referrer")


class CsrfAndOriginTests(Base):
    def test_mutations_need_the_session_bound_csrf_token(self):
        self.assertEqual(call("POST", "/extraction-runs", headers=self.alice.headers(csrf=False), json=RUN).status_code, 403)
        wrong = {**self.alice.headers(), "X-CSRF-Token": "x" * 43}
        self.assertEqual(call("POST", "/extraction-runs", headers=wrong, json=RUN).json()["error"]["code"], "csrf_failed")
        crossed = {**self.alice.headers(), "X-CSRF-Token": self.bob.csrf}  # another user's valid token
        self.assertEqual(call("POST", "/extraction-runs", headers=crossed, json=RUN).status_code, 403)
        self.assertEqual(call("POST", "/extraction-runs", actor=self.alice, json=RUN).status_code, 201)

    def test_foreign_origin_is_rejected_even_with_valid_cookie_and_csrf(self):
        headers = {**self.alice.headers(), "Origin": "https://evil.example"}
        response = call("POST", "/extraction-runs", headers=headers, json=RUN)
        self.assertEqual(response.status_code, 403)
        self.assertEqual(response.json()["error"]["code"], "origin_not_allowed")

    def test_reads_do_not_need_csrf(self):
        run = self.make_run(self.alice)
        self.assertEqual(call("GET", f"/extraction-runs/{run['id']}", headers=self.alice.headers(csrf=False)).status_code, 200)

    def test_credentialed_cors_is_limited_to_allow_listed_origins(self):
        ok = call("OPTIONS", "/auth/login", headers={"Origin": ORIGIN, "Access-Control-Request-Method": "POST", "Access-Control-Request-Headers": "content-type,x-csrf-token"})
        self.assertEqual(ok.headers["access-control-allow-origin"], ORIGIN)
        self.assertEqual(ok.headers["access-control-allow-credentials"], "true")
        evil = call("OPTIONS", "/auth/login", headers={"Origin": "https://evil.example", "Access-Control-Request-Method": "POST"})
        self.assertNotIn("access-control-allow-origin", evil.headers)


class OwnershipTests(Base):
    def test_unauthenticated_access_is_refused_everywhere_private(self):
        run = self.make_run(self.alice)
        for method, path in (("GET", f"/extraction-runs/{run['id']}"), ("GET", f"/extraction-runs/{run['id']}/reviews"), ("GET", f"/extraction-runs/{run['id']}/conflicts"), ("POST", "/extraction-runs"), ("GET", "/reviewer/extraction-runs")):
            self.assertEqual(call(method, path, json=RUN if method == "POST" else None).status_code, 401, path)
        for path in ("/extractions/nutrition", "/extractions/ingredients"):
            self.assertEqual(call("POST", path, files={"image": ("l.jpg", b"x", "image/jpeg")}).status_code, 401, path)

    def test_new_runs_belong_to_their_creator(self):
        run = self.make_run(self.alice)
        self.assertEqual(self.db_one(select(ExtractionRunModel.owner_user_id).where(ExtractionRunModel.id == UUID(run["id"]))), self.alice.user_id)
        self.assertEqual(self.db_one(select(SourceReferenceModel.owner_user_id).where(SourceReferenceModel.id == UUID(run["source"]["id"]))), self.alice.user_id)

    def test_ownership_cannot_be_assigned_through_the_request_body(self):
        response = call("POST", "/extraction-runs", actor=self.bob, json={**RUN, "owner_user_id": str(self.alice.user_id)})
        self.assertEqual(response.status_code, 422)

    def test_other_users_cannot_read_a_private_run_in_any_form(self):
        run = self.make_run(self.alice)
        for suffix in ("", "/reviews", "/conflicts"):
            response = call("GET", f"/extraction-runs/{run['id']}{suffix}", actor=self.bob)
            self.assertEqual(response.status_code, 404, suffix)  # 404, not 403: existence is not revealed
        self.assertEqual(call("GET", f"/extraction-runs/{run['id']}", actor=self.alice).status_code, 200)

    def test_other_users_cannot_modify_a_private_run(self):
        run = self.make_run(self.alice)
        candidate = run["candidates"][0]["id"]
        single = call("POST", f"/extraction-runs/{run['id']}/reviews", actor=self.bob, json={"original_field_id": candidate, "value": 999})
        batch = call("POST", f"/extraction-runs/{run['id']}/reviews/batch", actor=self.bob, json={"reviews": [{"original_field_id": candidate, "value": 999, "idempotency_key": "bob-attempt-0001"}]})
        self.assertEqual((single.status_code, batch.status_code), (404, 404))
        self.assertIsNone(self.db_one(select(ReviewEventModel.id)))
        self.assertIsNone(self.db_one(select(FieldRecordModel.id).where(FieldRecordModel.state != "extracted")))

    def test_a_private_source_cannot_be_borrowed_but_shared_sources_can(self):
        run = self.make_run(self.alice)
        stolen = call("POST", "/extraction-runs", actor=self.bob, json={"source_id": run["source"]["id"], "engine": "e", "mode": "m", "status": "empty"})
        self.assertEqual(stolen.status_code, 404)
        with self.factory() as session:
            shared = SourceReferenceModel(kind="catalogue_provider", locator="https://example.test/p", retrieved_at=datetime.now(UTC))
            session.add(shared)
            session.commit()
            shared_id = str(shared.id)
        self.assertEqual(call("POST", "/extraction-runs", actor=self.bob, json={"source_id": shared_id, "engine": "e", "mode": "m", "status": "empty"}).status_code, 201)

    def test_idempotency_keys_cannot_probe_or_replay_other_users_reviews(self):
        alice_run, bob_run = self.make_run(self.alice), self.make_run(self.bob)
        key = "shared-guessable-key-1"
        first = call("POST", f"/extraction-runs/{alice_run['id']}/reviews", actor=self.alice, json={"original_field_id": alice_run["candidates"][0]["id"], "value": 12, "idempotency_key": key})
        self.assertEqual(first.status_code, 201)
        probe = call("POST", f"/extraction-runs/{bob_run['id']}/reviews", actor=self.bob, json={"original_field_id": bob_run["candidates"][0]["id"], "value": 12, "idempotency_key": key})
        self.assertEqual(probe.status_code, 409)
        self.assertNotIn(alice_run["id"], probe.text)
        self.assertNotIn(str(self.alice.user_id), probe.text)

    def test_a_conflict_does_not_leak_the_other_users_data(self):
        alice_run = self.make_run(self.alice)
        bob_run = self.make_run(self.bob, candidates=[{"field_name": "sugars_g", "value": 7731}])
        with self.factory() as session:
            left = session.get(FieldRecordModel, UUID(alice_run["candidates"][0]["id"]))
            right = session.get(FieldRecordModel, UUID(bob_run["candidates"][0]["id"]))
            ReviewRepository(session).record_conflict(left=left, right=right)
            session.commit()
        mine = call("GET", f"/extraction-runs/{alice_run['id']}/conflicts", actor=self.alice)
        self.assertEqual(mine.json()["conflicts"], [])
        self.assertNotIn("7731", mine.text)
        self.assertEqual(len(call("GET", f"/extraction-runs/{alice_run['id']}/conflicts", actor=self.reviewer).json()["conflicts"]), 1)

    def test_users_cannot_enumerate_runs(self):
        self.assertEqual(call("GET", "/extraction-runs", actor=self.alice).status_code, 405)


class ReviewerAndRoleTests(Base):
    def test_review_is_attributed_to_the_real_user_and_role(self):
        run = self.make_run(self.alice)
        response = call("POST", f"/extraction-runs/{run['id']}/reviews", actor=self.alice, json={"original_field_id": run["candidates"][0]["id"], "value": 9})
        self.assertEqual(response.status_code, 201, response.text)
        with self.factory() as session:
            event = session.scalar(select(ReviewEventModel))
            field = session.get(FieldRecordModel, event.resulting_field_id)
        self.assertEqual((event.reviewer_user_id, event.reviewer_role), (self.alice.user_id, "user"))
        self.assertEqual(event.reviewer_id, str(self.alice.user_id))
        self.assertEqual(field.reviewer_user_id, self.alice.user_id)
        self.assertNotEqual(event.reviewer_id, "local-development-reviewer")

    def test_reviewer_can_open_and_review_any_run_and_it_is_audited(self):
        run = self.make_run(self.alice)
        self.assertEqual(call("GET", f"/extraction-runs/{run['id']}", actor=self.reviewer).status_code, 200)
        response = call("POST", f"/extraction-runs/{run['id']}/reviews", actor=self.reviewer, json={"original_field_id": run["candidates"][0]["id"], "value": 12})
        self.assertEqual(response.status_code, 201, response.text)
        with self.factory() as session:
            event = session.scalar(select(ReviewEventModel))
        self.assertEqual((event.reviewer_user_id, event.reviewer_role), (self.reviewer.user_id, "reviewer"))
        self.assertIn("review.run_accessed", self.audit_types())

    def test_an_owner_reading_their_own_run_is_not_logged_as_privileged_access(self):
        run = self.make_run(self.reviewer)
        call("GET", f"/extraction-runs/{run['id']}", actor=self.reviewer)
        self.assertNotIn("review.run_accessed", self.audit_types())

    def test_runs_without_an_owner_are_reviewer_only(self):
        with self.factory() as session:
            source = SourceReferenceModel(kind="label_image", locator="legacy://1", retrieved_at=datetime.now(UTC))
            session.add(source)
            session.flush()
            legacy = ExtractionRunModel(source_id=source.id, engine="rapidocr", mode="label", status="empty")
            session.add(legacy)
            session.commit()
            legacy_id = legacy.id
        self.assertEqual(call("GET", f"/extraction-runs/{legacy_id}", actor=self.alice).status_code, 404)
        self.assertEqual(call("GET", f"/extraction-runs/{legacy_id}", actor=self.reviewer).status_code, 200)

    def test_reviewer_queue_is_restricted_to_reviewers_and_admins(self):
        self.make_run(self.alice)
        self.assertEqual(call("GET", "/reviewer/extraction-runs", actor=self.alice).status_code, 403)
        for actor in (self.reviewer, self.admin):
            response = call("GET", "/reviewer/extraction-runs", actor=actor)
            self.assertEqual(response.status_code, 200)
            self.assertEqual(response.json()["runs"][0]["pending_fields"], 1)
        self.assertIn("review.queue_listed", self.audit_types())

    def test_queue_drops_runs_once_every_candidate_is_reviewed(self):
        run = self.make_run(self.alice)
        call("POST", f"/extraction-runs/{run['id']}/reviews", actor=self.alice, json={"original_field_id": run["candidates"][0]["id"], "value": 12})
        self.assertEqual(call("GET", "/reviewer/extraction-runs", actor=self.reviewer).json()["runs"], [])

    def test_role_endpoints_block_every_non_admin(self):
        for actor in (self.alice, self.bob, self.reviewer):
            for target in (actor.user_id, self.bob.user_id, self.admin.user_id):
                response = call("PUT", f"/admin/users/{target}/role", actor=actor, json={"role": "admin"})
                self.assertEqual(response.status_code, 403, (actor.email, target))
        self.assertEqual(call("PUT", f"/admin/users/{self.bob.user_id}/role", json={"role": "admin"}).status_code, 401)
        self.assertEqual(self.db_one(select(UserModel.role).where(UserModel.id == self.alice.user_id)), "user")

    def test_admin_grants_and_revokes_roles_with_immediate_effect_and_audit(self):
        self.assertEqual(call("GET", "/reviewer/extraction-runs", actor=self.bob).status_code, 403)
        granted = call("PUT", f"/admin/users/{self.bob.user_id}/role", actor=self.admin, json={"role": "reviewer"})
        self.assertEqual(granted.json()["user"]["role"], "reviewer")
        self.assertEqual(call("GET", "/reviewer/extraction-runs", actor=self.bob).status_code, 200)  # same session, no re-login
        call("PUT", f"/admin/users/{self.bob.user_id}/role", actor=self.admin, json={"role": "user"})
        self.assertEqual(call("GET", "/reviewer/extraction-runs", actor=self.bob).status_code, 403)
        with self.factory() as session:
            events = [e for e in session.scalars(select(AuditEventModel).order_by(AuditEventModel.created_at)) if e.event_type == "admin.role_changed"]
        self.assertEqual([(e.detail["from"], e.detail["to"]) for e in events], [("user", "reviewer"), ("reviewer", "user")])
        self.assertTrue(all(e.actor_user_id == self.admin.user_id for e in events))

    def test_role_endpoint_validation(self):
        self.assertEqual(call("PUT", f"/admin/users/{self.admin.user_id}/role", actor=self.admin, json={"role": "user"}).status_code, 409)  # no self-change
        self.assertEqual(call("PUT", f"/admin/users/{self.bob.user_id}/role", actor=self.admin, json={"role": "superuser"}).status_code, 422)
        self.assertEqual(call("PUT", f"/admin/users/{uuid4()}/role", actor=self.admin, json={"role": "user"}).status_code, 404)
        self.assertEqual(call("PUT", f"/admin/users/{self.bob.user_id}/role", headers=self.admin.headers(csrf=False), json={"role": "reviewer"}).status_code, 403)

    def test_database_rejects_unknown_roles(self):
        with self.factory() as session:
            session.add(UserModel(email="x@example.test", password_hash="h", role="root"))
            with self.assertRaises(IntegrityError):
                session.commit()


class OcrEndpointTests(Base):
    def test_ocr_is_rate_limited_per_user(self):
        install(self.factory, auth_rate_limit=1000, ocr_rate_limit=2)
        dora = create_actor(self.factory, "dora@example.test")
        codes = [call("POST", "/extractions/nutrition", actor=dora, files={"image": ("l.jpg", b"not an image", "image/jpeg")}).status_code for _ in range(3)]
        self.assertEqual(codes[:2], [422, 422])  # authenticated, reached the image validator, rejected as not an image
        self.assertEqual(codes[2], 429)


class PrimitiveTests(unittest.TestCase):
    def test_email_normalisation(self):
        self.assertEqual(security.normalize_email("  Alice@Example.COM "), "alice@example.com")
        for bad in ("", "a@b", "a b@example.com", "a@@example.com", "a..b@example.com", "x" * 250 + "@example.com"):
            with self.assertRaises(security.CredentialError, msg=bad):
                security.normalize_email(bad)

    def test_password_policy_is_length_based(self):
        security.validate_new_password("only lowercase words are fine", "a@example.com")
        for bad in ("short", "a" * 129, "aaaaaaaaaaaa", "alice@example.com"):
            with self.assertRaises(security.CredentialError):
                security.validate_new_password(bad, "alice@example.com")

    def test_hash_verify_roundtrip_and_garbage_hash(self):
        stored = security.hash_password("a long enough password")
        self.assertTrue(security.verify_password(stored, "a long enough password"))
        self.assertFalse(security.verify_password(stored, "another long password"))
        self.assertFalse(security.verify_password("not-a-hash", "x"))

    def test_tokens_are_unique_high_entropy_and_hashed(self):
        self.assertEqual(len({security.new_session_token()[0] for _ in range(50)}), 50)
        token, hashed = security.new_session_token()
        self.assertGreaterEqual(len(token), 43)
        self.assertEqual(hashed, security.hash_token(token))
        self.assertNotEqual(token, hashed)

    def test_rate_limiter_window(self):
        now = [0.0]
        limiter = RateLimiter(clock=lambda: now[0])
        self.assertEqual([limiter.allow("k", limit=2) for _ in range(3)], [True, True, False])
        self.assertTrue(limiter.allow("other", limit=2))
        now[0] = 61.0
        self.assertTrue(limiter.allow("k", limit=2))

    def test_production_requires_secure_cookies(self):
        key = "k" * 40  # production also requires a storage signing key; supply it so only the cookie rule is under test
        with patch.dict(os.environ, {"PARAKH_ENV": "production", "PARAKH_COOKIE_SECURE": "false", "PARAKH_STORAGE_SIGNING_KEY": key}):
            with self.assertRaisesRegex(ValueError, "COOKIE_SECURE"):
                Settings.from_environment()
        with patch.dict(os.environ, {"PARAKH_ENV": "production", "PARAKH_STORAGE_SIGNING_KEY": key}):
            os.environ.pop("PARAKH_COOKIE_SECURE", None)
            self.assertTrue(Settings.from_environment().cookie_secure)
        with patch.dict(os.environ, {"PARAKH_COOKIE_SAMESITE": "none", "PARAKH_COOKIE_SECURE": "false", "PARAKH_ENV": "development"}):
            with self.assertRaises(ValueError):
                Settings.from_environment()


if __name__ == "__main__":
    unittest.main()


class ManageUsersCliTests(unittest.TestCase):
    def setUp(self) -> None:
        sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
        self.engine, self.factory = make_database()
        install(self.factory)

    def tearDown(self) -> None:
        self.engine.dispose()

    def test_create_admin_then_promote_and_audit(self):
        import manage_users

        self.assertEqual(manage_users.run(["create", "--email", "Root@Example.test", "--role", "admin"], self.factory, lambda: PASSWORD), 0)
        self.assertEqual(manage_users.run(["create", "--email", "user@example.test"], self.factory, lambda: PASSWORD), 0)
        self.assertEqual(manage_users.run(["set-role", "--email", "user@example.test", "--role", "reviewer"], self.factory), 0)
        with self.factory() as session:
            roles = {u.email: u.role for u in session.scalars(select(UserModel))}
            events = [e.event_type for e in session.scalars(select(AuditEventModel))]
        self.assertEqual(roles, {"root@example.test": "admin", "user@example.test": "reviewer"})
        self.assertIn("cli.role_changed", events)

    def test_rejects_weak_password_duplicate_and_unknown_user(self):
        import manage_users

        self.assertEqual(manage_users.run(["create", "--email", "a@example.test"], self.factory, lambda: "short"), 1)
        self.assertEqual(manage_users.run(["create", "--email", "a@example.test"], self.factory, lambda: PASSWORD), 0)
        self.assertEqual(manage_users.run(["create", "--email", "a@example.test"], self.factory, lambda: PASSWORD), 1)
        self.assertEqual(manage_users.run(["set-role", "--email", "ghost@example.test", "--role", "admin"], self.factory), 1)
