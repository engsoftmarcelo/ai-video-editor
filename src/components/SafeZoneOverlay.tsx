import { AbsoluteFill } from 'remotion';

interface SafeZoneOverlayProps {
  show: boolean;
}

interface SafeZoneConfig {
  top: number;
  bottom: number;
  left: number;
  right: number;
  color: string;
  label: string;
}

const CANVAS_WIDTH = 1080;
const CANVAS_HEIGHT = 1920;

const SAFE_ZONES: SafeZoneConfig[] = [
  {
    top: 150,
    bottom: 320,
    left: 60,
    right: 120,
    color: '#3B82F6', // blue
    label: 'TikTok',
  },
  {
    top: 210,
    bottom: 310,
    left: 42,
    right: 42,
    color: '#EC4899', // pink
    label: 'Reels',
  },
  {
    top: 285,
    bottom: 285,
    left: 0,
    right: 0,
    color: '#EF4444', // red
    label: 'Shorts',
  },
];

const SafeZone: React.FC<SafeZoneConfig> = ({
  top,
  bottom,
  left,
  right,
  color,
  label,
}) => {
  const width = CANVAS_WIDTH - left - right;
  const height = CANVAS_HEIGHT - top - bottom;

  return (
    <div
      style={{
        position: 'absolute',
        top,
        left,
        width,
        height,
        border: `2px dashed ${color}`,
        opacity: 0.6,
        pointerEvents: 'none',
        boxSizing: 'border-box',
      }}
    >
      {/* Label in the top-left corner of the border */}
      <span
        style={{
          position: 'absolute',
          top: 4,
          left: 6,
          fontSize: 18,
          fontFamily: 'monospace',
          color,
          fontWeight: 700,
          letterSpacing: 1,
          lineHeight: 1,
          userSelect: 'none',
        }}
      >
        {label}
      </span>
    </div>
  );
};

export const SafeZoneOverlay: React.FC<SafeZoneOverlayProps> = ({ show }) => {
  if (!show) {
    return null;
  }

  return (
    <AbsoluteFill
      style={{
        zIndex: 999,
        pointerEvents: 'none',
      }}
    >
      {SAFE_ZONES.map((zone) => (
        <SafeZone key={zone.label} {...zone} />
      ))}
    </AbsoluteFill>
  );
};
