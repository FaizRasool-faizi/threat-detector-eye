import { useCallback, useEffect, useRef, useState } from "react";
import { createDemoCameras, fetchCameras } from "../services/api";
import type { Camera } from "../types";

export function useCameraRegistry(resetActiveCameraCount: () => void) {
  const [cameras, setCameras] = useState<Camera[]>([]);
  const [cameraRegistryState, setCameraRegistryState] = useState<"loading" | "success" | "empty" | "error">("loading");
  const [cameraRegistryError, setCameraRegistryError] = useState<string | null>(null);
  const [demoLayoutActive, setDemoLayoutActive] = useState(false);
  const registeredCameraIdsRef = useRef(new Set<string>());
  const requestVersion = useRef(0);

  const refreshCameraRegistry = useCallback(async () => {
    const version = ++requestVersion.current;
    setCameraRegistryState((current) => current === "success" || current === "empty" ? current : "loading");
    setCameraRegistryError(null);
    const result = await fetchCameras();
    if (version !== requestVersion.current) return;
    if (!result.ok) {
      setCameraRegistryError(result.error);
      setCameraRegistryState((current) => current === "success" || current === "empty" ? current : "error");
      return;
    }
    const registered = result.data;
    setDemoLayoutActive(false);
    registeredCameraIdsRef.current = new Set(registered.map((camera) => camera.id));
    setCameras(registered);
    setCameraRegistryState(registered.length ? "success" : "empty");
    resetActiveCameraCount();
  }, [resetActiveCameraCount]);

  useEffect(() => {
    void refreshCameraRegistry();
    return () => { requestVersion.current++; };
  }, [refreshCameraRegistry]);

  useEffect(() => {
    if (cameras.length > 0) return;
    const timer = window.setInterval(() => { void refreshCameraRegistry(); }, 3000);
    return () => window.clearInterval(timer);
  }, [cameras.length, refreshCameraRegistry]);

  const showDemoLayout = useCallback(() => {
    requestVersion.current++;
    registeredCameraIdsRef.current = new Set();
    setCameras(createDemoCameras());
    setDemoLayoutActive(true);
    setCameraRegistryError(null);
    setCameraRegistryState("success");
    resetActiveCameraCount();
  }, [resetActiveCameraCount]);

  const markRegistered = useCallback((cameraId: string) => {
    requestVersion.current++;
    registeredCameraIdsRef.current.add(cameraId);
    setDemoLayoutActive(false);
    setCameraRegistryError(null);
    setCameraRegistryState("success");
  }, []);

  return {
    cameras, setCameras, cameraRegistryState, cameraRegistryError, demoLayoutActive,
    registeredCameraIdsRef, refreshCameraRegistry, showDemoLayout, markRegistered,
  };
}
