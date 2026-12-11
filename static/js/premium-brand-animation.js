(function () {
  const reducedMotion = window.matchMedia
    && window.matchMedia('(prefers-reduced-motion: reduce)').matches;
  if (reducedMotion) {
    return;
  }

  const brandMarks = Array.from(document.querySelectorAll('[data-premium-brand]'))
    .filter(function (brandMark) {
      const suffix = brandMark.querySelector('.premium-brand-suffix');
      return suffix && window.getComputedStyle(suffix).display !== 'none';
    });
  if (!brandMarks.length) {
    return;
  }

  const animationKey = 'abhihub-premium-brand-animation-played';
  try {
    if (window.sessionStorage.getItem(animationKey) === '1') {
      return;
    }
    window.sessionStorage.setItem(animationKey, '1');
  } catch (error) {
    // Continue with a single animation for this page when storage is unavailable.
  }

  brandMarks.forEach(function (brandMark) {
    brandMark.classList.add('premium-brand--animate');
  });
})();
