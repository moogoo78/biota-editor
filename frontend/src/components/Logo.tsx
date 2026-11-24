/** BiotaEditor mark: a leaf whose midrib is a check (a checklist of taxa). Same artwork as public/favicon.svg. */
export function LogoMark({ size = 28 }: { size?: number }) {
  return (
    <svg className="logo-mark" width={size} height={size} viewBox="0 0 32 32" aria-hidden="true" focusable="false">
      <rect width="32" height="32" rx="8" fill="var(--surface-primary-high)" />
      <path d="M8.5 23.5C7.5 14.5 13.5 7.5 24.5 7.5C24.5 18.5 17.5 24.5 8.5 23.5Z" fill="#fff" />
      <path d="M8.7 22.1L9.9 23.3L6.85 26.35A0.85 0.85 0 0 1 5.65 25.15Z" fill="#fff" />
      <path d="M13.33 15.34L15.6 17.55L19.85 11.67L21.75 13.13L15.7 20.95L11.67 17.06Z" fill="var(--surface-primary-high)" />
      <circle cx="12.5" cy="16.2" r="1.2" fill="var(--surface-primary-high)" />
      <circle cx="20.8" cy="12.4" r="1.2" fill="var(--surface-primary-high)" />
    </svg>
  );
}

/** Mark + "BiotaEditor" wordmark. */
export default function Logo({ size = 28 }: { size?: number }) {
  return (
    <span className="logo">
      <LogoMark size={size} />
      <span className="logo-word">Biota<b>Editor</b></span>
    </span>
  );
}
