// Next keeps inactive routes in the DOM. React detaches their refs when hidden.
export function pauseOnExit(media: HTMLMediaElement | null) {
  if (!media) return;
  const pause = () => media.pause();
  window.addEventListener("pagehide", pause);
  return () => {
    window.removeEventListener("pagehide", pause);
    pause();
  };
}
