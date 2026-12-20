let currentController = new AbortController();

export function getBrandRequestSignal(): AbortSignal {
  return currentController.signal;
}

export function abortInFlightBrandRequests(): void {
  currentController.abort("brand-context-changed");
  currentController = new AbortController();
}
