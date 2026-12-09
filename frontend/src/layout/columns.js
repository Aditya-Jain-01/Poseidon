export const CENTER_MIN_WIDTH = 480;
const SIDEBAR_MIN_WIDTH = 220;
const SIDEBAR_MAX_WIDTH = 360;
const DETAILS_MIN_WIDTH = 280;
const DETAILS_MAX_WIDTH = 850;
export const MOBILE_BREAKPOINT = 760;
export const SIDEBAR_WIDTH = 264;
export const INSPECTOR_WIDTH = 336;
const INSPECTOR_DOCK_BREAKPOINT = 1100;

const clamp = (value, min, max) => Math.min(Math.max(value, min), max);

export function computeWorkspaceColumns({
  viewportWidth,
  sidebarPreferred = SIDEBAR_WIDTH,
  detailsPreferred = INSPECTOR_WIDTH,
  sidebarCollapsed = false,
  detailsOpen = false,
}) {
  const mobile = viewportWidth <= MOBILE_BREAKPOINT;
  const rail = 0;
  const detailsOverlay = detailsOpen && viewportWidth < INSPECTOR_DOCK_BREAKPOINT;
  let sidebar = sidebarCollapsed ? (mobile ? 0 : 56) : clamp(sidebarPreferred, SIDEBAR_MIN_WIDTH, SIDEBAR_MAX_WIDTH);
  if (mobile) sidebar = Math.min(sidebar, 304, viewportWidth * .84);
  let details = 0;
  if (detailsOpen) {
    details = detailsOverlay
      ? Math.min(340, viewportWidth * .90)
      : clamp(detailsPreferred, DETAILS_MIN_WIDTH, Math.min(DETAILS_MAX_WIDTH, viewportWidth * .65));
  }

  if (!mobile) {
    const available = Math.max(0, viewportWidth - rail - CENTER_MIN_WIDTH);
    if (!sidebarCollapsed) sidebar = Math.min(sidebar, available);
    if (detailsOpen && !detailsOverlay) {
      details = Math.min(details, Math.max(DETAILS_MIN_WIDTH, available - sidebar));
      sidebar = Math.min(sidebar, available - details);
    }
  }

  return {
    rail,
    sidebar,
    details,
    detailsOverlay,
    gridSidebar: mobile ? 0 : sidebar,
    gridDetails: detailsOverlay ? 0 : details,
  };
}
