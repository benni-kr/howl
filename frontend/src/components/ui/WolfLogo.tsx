import React from "react";
import wolfLogoUrl from "../../assets/wolf-logo.svg";

interface WolfLogoProps {
  size?: number;
  className?: string;
  style?: React.CSSProperties;
}

// The production build supplies a filename; the offline bundle supplies a data URL
// containing literal SVG quotes. Encode those quotes before building the CSS URL.
const wolfMask = `url("${wolfLogoUrl.replace(/"/g, "%22")}")`;

export const WolfLogo: React.FC<WolfLogoProps> = ({ size = 32, className = "", style }) => {
  return (
    <span
      className={`wolf-logo ${className}`}
      style={{
        display: "inline-block",
        flexShrink: 0,
        width: `${size}px`,
        height: `${size}px`,
        backgroundColor: "currentColor",
        WebkitMaskImage: wolfMask,
        WebkitMaskSize: "contain",
        WebkitMaskRepeat: "no-repeat",
        WebkitMaskPosition: "center",
        maskImage: wolfMask,
        maskSize: "contain",
        maskRepeat: "no-repeat",
        maskPosition: "center",
        ...style,
      }}
    />
  );
};
