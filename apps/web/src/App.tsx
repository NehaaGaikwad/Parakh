import { Link, Route, Routes } from "react-router-dom";
import { AccountPage } from "./account/AccountPage";
import { AuthPage } from "./auth/AuthPage";
import { useAuth } from "./auth/AuthContext";
import { Layout } from "./components/Layout";
import { CollectionPage } from "./pages/CollectionPage";
import { ComparePage } from "./pages/ComparePage";
import { DietPage } from "./diet/DietPage";
import { ExplorePage } from "./pages/ExplorePage";
import { FoodPage } from "./pages/FoodPage";
import { HomePage } from "./pages/HomePage";
import { AboutPage, AccountDeletionPage, MethodologyPage, PrivacyPage, TermsPage } from "./pages/InfoPages";
import { InsightsPage } from "./pages/InsightsPage";
import { ProductPage } from "./pages/ProductPage";
import { ReportPage } from "./pages/ReportPage";
import { ScanPage } from "./pages/ScanPage";
import { ScansPage } from "./scans/ScansPage";

const NotFound = () => <div className="empty-state tall"><h1>Page not found</h1><Link className="primary-button" to="/">Back to home</Link></div>;

function App() {
  const auth = useAuth();
  return (
    <Layout>
      {auth.state.status === "loading" ? <div className="empty-state" role="status">Loading…</div> : (
        <Routes>
          <Route path="/" element={<HomePage />} />
          <Route path="/products" element={<ExplorePage />} />
          <Route path="/products/:barcode" element={<ProductPage />} />
          <Route path="/foods/:foodId" element={<FoodPage />} />
          <Route path="/diet" element={<DietPage />} />
          <Route path="/scan" element={<ScanPage />} />
          <Route path="/compare" element={<ComparePage />} />
          <Route path="/saved" element={<CollectionPage key="saved" kind="saved" />} />
          <Route path="/history" element={<CollectionPage key="history" kind="history" />} />
          <Route path="/insights" element={<InsightsPage />} />
          <Route path="/reports/:reportId" element={<ReportPage />} />
          <Route path="/scans" element={<ScansPage />} />
          <Route path="/account" element={<AccountPage />} />
          <Route path="/login" element={<AuthPage />} />
          <Route path="/register" element={<AuthPage initialMode="register" />} />
          <Route path="/about" element={<AboutPage />} />
          <Route path="/methodology" element={<MethodologyPage />} />
          <Route path="/privacy" element={<PrivacyPage />} />
          <Route path="/terms" element={<TermsPage />} />
          <Route path="/account-deletion" element={<AccountDeletionPage />} />
          <Route path="*" element={<NotFound />} />
        </Routes>
      )}
    </Layout>
  );
}

export default App;
