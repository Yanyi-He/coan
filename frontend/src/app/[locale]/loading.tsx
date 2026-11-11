export default function Loading() {
  return (
    <div className="l-container l-section" aria-busy="true">
      <div className="c-skeleton" style={{ height: 48, width: "40%" }} />
      <div className="c-skeleton" style={{ height: 20, width: "60%", marginTop: 16 }} />
      <div className="c-skeleton" style={{ height: 240, marginTop: 40 }} />
    </div>
  );
}
