import { useFrame, type ThreeElements } from "@react-three/fiber";
import { useRef } from "react";
import * as THREE from "three";

const PARENT = new THREE.Quaternion();

/** A group whose children always face the camera, whatever the groups above it do. */
export function Billboard({ children, ...props }: ThreeElements["group"]) {
  const outer = useRef<THREE.Group>(null);
  const inner = useRef<THREE.Group>(null);

  useFrame(({ camera }) => {
    if (!outer.current || !inner.current) return;
    outer.current.getWorldQuaternion(PARENT).invert();
    camera.getWorldQuaternion(inner.current.quaternion).premultiply(PARENT);
  });

  return (
    <group ref={outer} {...props}>
      <group ref={inner}>{children}</group>
    </group>
  );
}
