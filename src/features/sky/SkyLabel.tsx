import { useFrame, useThree } from "@react-three/fiber";
import { useLayoutEffect, useRef, type ReactNode } from "react";
import { createRoot, type Root } from "react-dom/client";
import * as THREE from "three";

/** Below the docked detail panels, which sit at `z-20`; nearer labels above farther ones. */
const TOP_Z = 10;
/** Pixels a label may be out of place before it is moved. */
const EPSILON = 0.001;

const POINT = new THREE.Vector3();
const FORWARD = new THREE.Vector3();

/**
 * DOM centred on a point of the scene, at a constant screen size, never taking the pointer.
 *
 * It has a React root of its own: the canvas is drawn by another renderer, which cannot hold DOM.
 */
export function SkyLabel({ position, children }: { position: [number, number, number]; children: ReactNode }) {
  const { gl, events, camera, size } = useThree();
  const overlay = (events.connected as HTMLElement | undefined) ?? gl.domElement.parentElement;
  const anchor = useRef<THREE.Group>(null);
  const label = useRef<{ element: HTMLElement; root: Root } | null>(null);
  const placed = useRef({ x: NaN, y: NaN });

  const place = () => {
    if (!anchor.current || !label.current) return;
    camera.updateMatrixWorld();
    anchor.current.updateWorldMatrix(true, false);
    POINT.setFromMatrixPosition(anchor.current.matrixWorld).sub(camera.position);
    const distance = POINT.length();
    const behind = POINT.dot(camera.getWorldDirection(FORWARD)) < 0;
    POINT.add(camera.position).project(camera);
    const x = ((POINT.x + 1) * size.width) / 2;
    const y = ((1 - POINT.y) * size.height) / 2;
    if (Math.abs(placed.current.x - x) <= EPSILON && Math.abs(placed.current.y - y) <= EPSILON) return;
    placed.current = { x, y };
    const { near, far } = camera;
    const { style } = label.current.element;
    style.display = behind ? "none" : "block";
    style.zIndex = `${Math.round((TOP_Z * (far - distance)) / (far - near))}`;
    style.transform = `translate3d(${x}px,${y}px,0)`;
  };

  // The element and its root are made and dropped together. A second root on the same element
  // clears it under the first, which then throws as it unmounts and takes the sky down.
  useLayoutEffect(() => {
    const element = document.createElement("div");
    element.style.cssText = "position:absolute;top:0;left:0;transform-origin:0 0";
    const root = createRoot(element);
    label.current = { element, root };
    placed.current = { x: NaN, y: NaN };
    return () => {
      label.current = null;
      root.unmount();
    };
  }, []);

  useLayoutEffect(() => {
    const element = label.current?.element;
    if (!overlay || !element) return;
    place();
    overlay.appendChild(element);
    return () => element.remove();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [overlay]);

  useLayoutEffect(() => {
    label.current?.root.render(
      <div
        style={{
          position: "absolute",
          transform: "translate3d(-50%,-50%,0)",
          pointerEvents: "none",
          userSelect: "none",
        }}
      >
        {children}
      </div>,
    );
  });

  useFrame(place);

  return <group ref={anchor} position={position} />;
}
