/** One symbolic mark per assistant, all variations on the ring-and-dot of the COAN mark. No figures. */
export function AgentSymbol({ kind }: { kind: "settlement" | "career" | "language" | "wellbeing" }) {
  return (
    <svg viewBox="0 0 120 90" aria-hidden="true" fill="none" stroke="currentColor" strokeWidth="1.4">
      {kind === "settlement" ? (
        <>
          <circle cx="60" cy="45" r="26" />
          <circle cx="60" cy="45" r="3.5" fill="currentColor" stroke="none" />
          <path d="M60 19v-8M60 79v-8M34 45h-8M94 45h-8" />
        </>
      ) : kind === "career" ? (
        <>
          <circle cx="60" cy="45" r="10" />
          <circle cx="60" cy="45" r="3" fill="currentColor" stroke="none" />
          {[[24, 22], [96, 22], [24, 68], [96, 68]].map(([x, y]) => (
            <g key={`${x}-${y}`}>
              <circle cx={x} cy={y} r="7" />
              <path d={`M${x} ${y}L60 45`} strokeDasharray="2 3" />
            </g>
          ))}
        </>
      ) : kind === "language" ? (
        <>
          <circle cx="46" cy="45" r="20" />
          <circle cx="74" cy="45" r="20" />
          <circle cx="60" cy="45" r="3" fill="currentColor" stroke="none" />
        </>
      ) : (
        <>
          <circle cx="60" cy="45" r="28" strokeDasharray="3 5" />
          <circle cx="60" cy="45" r="16" />
          <circle cx="60" cy="45" r="3" fill="currentColor" stroke="none" />
        </>
      )}
    </svg>
  );
}
