import { Link, useParams } from "react-router-dom";
import { labelReports } from "../lib/labelReports";

export function ReportPage() {
  const { reportId = "" } = useParams();
  const report = labelReports.list().find((item) => item.id === reportId);
  if (!report) return <div className="empty-state tall"><h1>Label report unavailable</h1><p>This report is stored only in this browser and may have been cleared.</p></div>;
  const values = Object.entries(report.reviewedNutrition ?? report.originalNutrition);
  const ingredients = report.reviewedIngredients ?? report.originalIngredients;
  return (
    <>
      <div className="page-head"><span className="eyebrow">Label report</span><h1>What we read from your photo</h1><p>Saved {new Date(report.createdAt).toLocaleString("en-IN")} · {report.state}</p>{report.barcode && <Link className="ghost-button" to={`/products/${report.barcode}`}>Find the matching product</Link>}</div>
      <div className="panels">
        <section className="panel"><h2>Nutrition</h2>{values.length ? <table><tbody>{values.map(([name, value]) => <tr key={name}><th scope="row">{name.replace(/_/g, " ")}</th><td>{value.value} {value.unit ?? ""}</td></tr>)}</tbody></table> : <p>No nutrition values were found in this image.</p>}</section>
        <section className="panel"><h2>Ingredients</h2><p className="ingredient-text">{ingredients.length ? ingredients.join(", ") : "No readable ingredient text was found. Try a closer photo of the ingredient panel."}</p></section>
      </div>
      <p className="source-note">This is a machine reading of a photo, not a verified product record or nutrition assessment.</p>
    </>
  );
}
