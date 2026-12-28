import React, { useEffect, useState } from "react";
import QRCode from "qrcode";

interface LanQrCodeProps {
  value: string;
  size?: number;
}

export function LanQrCode({ value, size = 148 }: LanQrCodeProps) {
  const [dataUrl, setDataUrl] = useState<string>("");

  useEffect(() => {
    let active = true;
    QRCode.toDataURL(value, {
      width: size * 2,
      margin: 2,
      errorCorrectionLevel: "M",
      color: { dark: "#1a365d", light: "#ffffff" },
    })
      .then((url) => {
        if (active) setDataUrl(url);
      })
      .catch(() => {
        if (active) setDataUrl("");
      });
    return () => {
      active = false;
    };
  }, [value, size]);

  if (!dataUrl) {
    return (
      <div
        style={{
          width: size,
          height: size,
          display: "flex",
          alignItems: "center",
          justifyContent: "center",
          background: "#f8fafc",
          border: "1px solid #cbd5e1",
          borderRadius: 10,
          fontSize: 12,
          color: "#64748b",
        }}
      >
        QR...
      </div>
    );
  }

  return (
    <img
      src={dataUrl}
      alt={`QR ${value}`}
      width={size}
      height={size}
      style={{
        display: "block",
        borderRadius: 10,
        border: "1px solid #cbd5e1",
        background: "#ffffff",
        padding: 4,
        flexShrink: 0,
      }}
    />
  );
}
