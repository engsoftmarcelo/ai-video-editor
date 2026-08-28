import { AbsoluteFill, OffthreadVideo, staticFile } from 'remotion';

interface VideoLayerProps {
  videoSrc: string;
}

export const VideoLayer: React.FC<VideoLayerProps> = ({ videoSrc }) => {
  return (
    <AbsoluteFill>
      <OffthreadVideo
        src={staticFile(videoSrc)}
        style={{
          width: '100%',
          height: '100%',
          objectFit: 'cover',
        }}
      />
    </AbsoluteFill>
  );
};
