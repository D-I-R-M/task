import React from "react";
import { Link, useLocation } from "react-router-dom";
import { Card } from "../components/ui.jsx";

export default function NotFound() {
  const { pathname } = useLocation();
  return (
    <Card title="Page not found">
      <p>There is no page at <code>{pathname}</code>.</p>
      <Link to="/" className="btn-link">Go to the overview →</Link>
    </Card>
  );
}
