import React, { useEffect, useRef, useState } from 'react';
import { Camera, ImagePlus, RefreshCw, X, Zap } from 'lucide-react';

interface BillScannerProps {
  onCapture: (file: File) => void;
  onClose: () => void;
}

export const BillScanner: React.FC<BillScannerProps> = ({ onCapture, onClose }) => {
  const videoRef = useRef<HTMLVideoElement | null>(null);
  const canvasRef = useRef<HTMLCanvasElement | null>(null);
  const streamRef = useRef<MediaStream | null>(null);
  const fallbackInputRef = useRef<HTMLInputElement | null>(null);

  const [cameraError, setCameraError] = useState<string | null>(null);
  const [cameraReady, setCameraReady] = useState(false);
  const [facingMode, setFacingMode] = useState<'environment' | 'user'>('environment');
  const [torchOn, setTorchOn] = useState(false);
  const [torchSupported, setTorchSupported] = useState(false);

  useEffect(() => {
    let active = true;

    async function startCamera() {
      setCameraError(null);
      setCameraReady(false);
      setTorchOn(false);
      setTorchSupported(false);

      if (!navigator.mediaDevices || !navigator.mediaDevices.getUserMedia) {
        setCameraError(
          'Live camera preview is not supported in this browser. Use the native camera picker below.',
        );
        return;
      }

      try {
        if (streamRef.current) {
          streamRef.current.getTracks().forEach((t) => t.stop());
        }

        const stream = await navigator.mediaDevices.getUserMedia({
          video: {
            facingMode: { ideal: facingMode },
            width: { ideal: 1920 },
            height: { ideal: 1080 },
          },
          audio: false,
        });

        if (!active) {
          stream.getTracks().forEach((t) => t.stop());
          return;
        }

        streamRef.current = stream;
        const track = stream.getVideoTracks()[0];
        if (track && typeof track.getCapabilities === 'function') {
          const caps = track.getCapabilities() as MediaTrackCapabilities & { torch?: boolean };
          if (caps.torch) {
            setTorchSupported(true);
          }
        }

        if (videoRef.current) {
          videoRef.current.srcObject = stream;
          await videoRef.current.play();
          if (active) setCameraReady(true);
        }
      } catch (err) {
        if (!active) return;
        const name = err instanceof DOMException ? err.name : '';
        if (name === 'NotAllowedError' || name === 'PermissionDeniedError') {
          setCameraError(
            'Camera permission was denied. You can allow camera access in browser settings or use the native camera / photo picker below.',
          );
        } else {
          setCameraError(
            'Unable to access live camera on this device. Use the native camera / photo picker below.',
          );
        }
      }
    }

    startCamera();

    return () => {
      active = false;
      if (streamRef.current) {
        streamRef.current.getTracks().forEach((t) => t.stop());
        streamRef.current = null;
      }
    };
  }, [facingMode]);

  const toggleTorch = async () => {
    const track = streamRef.current?.getVideoTracks()[0];
    if (!track) return;
    try {
      const next = !torchOn;
      await track.applyConstraints({
        advanced: [{ torch: next } as MediaTrackConstraintSet],
      });
      setTorchOn(next);
    } catch {
      // Ignore unsupported torch constraint failures
    }
  };

  const handleCaptureFrame = () => {
    const video = videoRef.current;
    const canvas = canvasRef.current;
    if (!video || !canvas) return;

    const width = video.videoWidth || 1280;
    const height = video.videoHeight || 960;
    canvas.width = width;
    canvas.height = height;
    const ctx = canvas.getContext('2d');
    if (!ctx) return;
    ctx.drawImage(video, 0, 0, width, height);

    canvas.toBlob(
      (blob) => {
        if (!blob) return;
        const file = new File([blob], `electricity-bill-${Date.now()}.jpg`, {
          type: 'image/jpeg',
        });
        onCapture(file);
      },
      'image/jpeg',
      0.92,
    );
  };

  const handleFallbackFile = (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (file) {
      onCapture(file);
    }
  };

  return (
    <div
      className="fixed inset-0 z-50 flex flex-col bg-slate-950 text-white"
      role="dialog"
      aria-modal="true"
      aria-label="Utility Bill Camera Scanner"
    >
      <div className="flex items-center justify-between px-4 py-3.5 border-b border-white/10">
        <button
          type="button"
          onClick={onClose}
          className="inline-flex h-10 w-10 items-center justify-center rounded-full text-slate-200 hover:bg-white/10"
          aria-label="Close camera"
        >
          <X className="h-5 w-5" />
        </button>
        <div className="text-center">
          <p className="text-sm font-semibold tracking-tight">Utility Bill Capture</p>
          <p className="text-xs text-slate-300">Take a clear photo of your recent electricity bill</p>
        </div>
        <button
          type="button"
          onClick={() => setFacingMode((m) => (m === 'environment' ? 'user' : 'environment'))}
          className="inline-flex h-10 w-10 items-center justify-center rounded-full text-slate-200 hover:bg-white/10"
          aria-label="Switch camera"
        >
          <RefreshCw className="h-4 w-4" />
        </button>
      </div>

      <div className="relative flex-1 flex items-center justify-center overflow-hidden p-4">
        {cameraError ? (
          <div className="max-w-sm rounded-2xl border border-white/15 bg-slate-900/90 p-6 text-center">
            <Camera className="mx-auto mb-3 h-9 w-9 text-solar-400" />
            <p className="text-sm text-slate-200 leading-relaxed mb-5">{cameraError}</p>
            <button
              type="button"
              onClick={() => fallbackInputRef.current?.click()}
              className="w-full rounded-xl bg-solar-600 px-4 py-3 text-sm font-semibold text-white hover:bg-solar-500"
            >
              Open Device Camera / Photo Picker
            </button>
          </div>
        ) : (
          <div className="relative w-full max-w-md h-full max-h-[68vh] rounded-2xl overflow-hidden border-2 border-solar-400/70 bg-black shadow-2xl">
            <video
              ref={videoRef}
              playsInline
              muted
              className="h-full w-full object-cover"
            />
            <div className="pointer-events-none absolute inset-4 rounded-xl border-2 border-dashed border-white/60" />
            <div className="pointer-events-none absolute bottom-3 left-0 right-0 text-center">
              <span className="inline-block rounded-full bg-black/65 px-3 py-1 text-xs font-medium text-slate-100">
                Align units consumed and bill amount inside the frame
              </span>
            </div>
          </div>
        )}
      </div>

      <canvas ref={canvasRef} className="hidden" />
      <input
        ref={fallbackInputRef}
        type="file"
        accept="image/*"
        capture="environment"
        className="hidden"
        onChange={handleFallbackFile}
      />

      <div className="safe-bottom border-t border-white/10 bg-slate-950/95 px-6 py-4">
        <div className="mx-auto flex max-w-md items-center justify-between">
          <button
            type="button"
            onClick={toggleTorch}
            disabled={!torchSupported}
            className="inline-flex h-11 w-11 items-center justify-center rounded-full border border-white/20 text-slate-200 disabled:opacity-35 hover:bg-white/10"
            aria-label="Toggle flash"
            title={torchSupported ? 'Toggle flash' : 'Flash unavailable'}
          >
            <Zap className={`h-5 w-5 ${torchOn ? 'text-solar-400' : ''}`} />
          </button>

          <button
            type="button"
            onClick={handleCaptureFrame}
            disabled={!cameraReady}
            aria-label="Capture electricity bill"
            className="flex h-16 w-16 items-center justify-center rounded-full border-4 border-solar-400 bg-white p-1 transition active:scale-95 disabled:opacity-40"
          >
            <span className="h-full w-full rounded-full bg-white ring-1 ring-slate-300" />
          </button>

          <button
            type="button"
            onClick={() => fallbackInputRef.current?.click()}
            className="inline-flex h-11 w-11 items-center justify-center rounded-full border border-white/20 text-slate-200 hover:bg-white/10"
            aria-label="Choose from device camera or library"
            title="Native camera / gallery"
          >
            <ImagePlus className="h-5 w-5" />
          </button>
        </div>
      </div>
    </div>
  );
};
