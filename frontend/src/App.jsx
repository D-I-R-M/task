import React, { useEffect, useState } from "react";
import { NavLink, Route, Routes } from "react-router-dom";
import Overview from "./pages/Overview.jsx";
import Inventory from "./pages/Inventory.jsx";
import AssetDetail from "./pages/AssetDetail.jsx";
import Plan from "./pages/Plan.jsx";
import Method from "./pages/Method.jsx";
import Login from "./pages/Login.jsx";
import NotFound from "./pages/NotFound.jsx";
import { api, SIGNED_OUT } from "./api.js";
import { ErrorBox, Loading } from "./components/ui.jsx";

export default function App() {
  const [signedIn, setSignedIn] = useState(null); // null until the server has answered
  const [error, setError] = useState(null);

  useEffect(() => {
    const signedOut = () => setSignedIn(false);
    window.addEventListener(SIGNED_OUT, signedOut);
    api.session().then((s) => setSignedIn(s.authenticated)).catch(setError);
    return () => window.removeEventListener(SIGNED_OUT, signedOut);
  }, []);

  const signIn = () => { setError(null); setSignedIn(true); };
  // Only show the sign-in page once the server has really ended the session.
  const signOut = () => api.logout().then(() => { setError(null); setSignedIn(false); }).catch(setError);

  return (
    <div className="app">
      <header className="topbar">
        <div className="brand">
          <span className="brand-mark" aria-hidden="true">⚡</span>
          <div>
            <div className="brand-name">Substation Asset Planner</div>
            <div className="brand-sub">Condition-based risk &amp; maintenance planning</div>
          </div>
        </div>
        {signedIn && (
          <nav>
            <NavLink to="/" end>Overview</NavLink>
            <NavLink to="/assets">Inventory</NavLink>
            <NavLink to="/plan">Plan</NavLink>
            <NavLink to="/method">Method</NavLink>
            <button type="button" className="sign-out" onClick={signOut}>Sign out</button>
          </nav>
        )}
      </header>
      <main>
        <ErrorBox error={error} />
        {signedIn === null && !error && <Loading />}
        {signedIn === false && <Login onSignedIn={signIn} />}
        {signedIn && (
          <Routes>
            <Route path="/" element={<Overview />} />
            <Route path="/assets" element={<Inventory />} />
            <Route path="/assets/:id" element={<AssetDetail />} />
            <Route path="/plan" element={<Plan />} />
            <Route path="/method" element={<Method />} />
            <Route path="*" element={<NotFound />} />
          </Routes>
        )}
      </main>
      <footer className="foot">
        Synthetic data for a fictional utility. Method after Ofgem CNAIM; DGA limits IEEE C57.104-2008.
      </footer>
    </div>
  );
}
