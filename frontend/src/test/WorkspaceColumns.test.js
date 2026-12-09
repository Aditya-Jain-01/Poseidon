import { expect, it } from 'vitest';
import { computeWorkspaceColumns } from '../layout/columns';

it('docks the inspector at 1100 px and overlays it below that breakpoint', () => {
  expect(computeWorkspaceColumns({ viewportWidth: 1100, detailsOpen: true })).toMatchObject({
    gridSidebar: 264, gridDetails: 336, detailsOverlay: false,
  });
  expect(computeWorkspaceColumns({ viewportWidth: 1099, detailsOpen: true })).toMatchObject({
    gridSidebar: 264, gridDetails: 0, details: 340, detailsOverlay: true,
  });
});

it('keeps both drawers inside a narrow viewport', () => {
  const width = 320;
  const columns = computeWorkspaceColumns({ viewportWidth: width, sidebarPreferred: 340, detailsOpen: true });
  expect(columns.gridSidebar).toBe(0);
  expect(columns.sidebar).toBeLessThanOrEqual(width * .84);
  expect(columns.details).toBeLessThanOrEqual(width * .90);
});
