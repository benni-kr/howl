import { useLayoutEffect, useState } from "react";

/** Measure the actual canvas host's content box, not the window minus guessed padding. */
export function useStageSize(fillHeight = false) {
  const [container, setContainer] = useState<HTMLDivElement | null>(null);
  const [size, setSize] = useState({ width: 0, height: 0 });

  useLayoutEffect(() => {
    if (!container) return;
    const update = () => {
      const style = getComputedStyle(container);
      const width = Math.floor(
        container.clientWidth - parseFloat(style.paddingLeft) - parseFloat(style.paddingRight),
      );
      const height = fillHeight
        ? Math.floor(
            container.clientHeight - parseFloat(style.paddingTop) - parseFloat(style.paddingBottom),
          )
        : window.innerWidth <= 1024
          ? width
          : Math.max(300, Math.min(720, window.innerHeight - 230));
      const next = { width: Math.max(0, width), height: Math.max(0, height) };
      setSize((previous) =>
        previous.width === next.width && previous.height === next.height ? previous : next,
      );
    };

    const observer = new ResizeObserver(update);
    observer.observe(container);
    window.addEventListener("resize", update);
    update();
    return () => {
      observer.disconnect();
      window.removeEventListener("resize", update);
    };
  }, [container, fillHeight]);

  return { ...size, containerRef: setContainer };
}
