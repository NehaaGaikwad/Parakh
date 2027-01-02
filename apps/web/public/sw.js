// Shows diet reminders sent by the server, even when no Parakh tab is open.
self.addEventListener("push", (event) => {
  const data = event.data ? event.data.json() : {};
  event.waitUntil(self.registration.showNotification(data.title || "Parakh reminder", {
    body: data.body || "", tag: data.tag, icon: "/assets/branding/favicon.png", data: { url: data.url || "/diet" },
  }));
});
self.addEventListener("notificationclick", (event) => {
  event.notification.close();
  event.waitUntil(self.clients.openWindow(event.notification.data.url));
});
