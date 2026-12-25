import { useThree } from "@react-three/fiber";
import { useEffect, useSyncExternalStore } from "react";
import * as THREE from "three";

import { ATMOSPHERE_SPHERE, PLANET_LAYERS, PLANET_SPHERE } from "./planetMaterials";
import { SHIP_GEOMETRY, createHullMaterial } from "./shipSurface";

/**
 * Compiles the cohort browser's shader programs ahead of time and **keeps them alive for the life
 * of the canvas**. Linking `PLANET_FRAGMENT` on first draw froze Windows for 4.4 s.
 *
 * `compileAsync` links without blocking. The materials below are never disposed, so three's
 * refcount never drops the programs.
 *
 * The warm material must produce the *same program key* as the drawn one, so both are built from
 * `PLANET_LAYERS` and the scene may contain **no lights** (`shipSurface.ts`).
 */
export function ProgramWarmth() {
  const gl = useThree((state) => state.gl);
  const camera = useThree((state) => state.camera);

  useEffect(() => {
    // After first paint, not during it: the app's opening frames are the one
    // moment this work could still be felt on a driver without the parallel
    // compile extension.
    const timer = window.setTimeout(() => warm(gl, camera), WARM_DELAY_MS);
    return () => window.clearTimeout(timer);
  }, [gl, camera]);

  return null;
}

const WARM_DELAY_MS = 400;

/**
 * True once the cohort browser's programs are linked. Until then a world is
 * drawn as a flat stand-in (`CohortSky.tsx`), so a visit that beats the warm-up
 * — the app opened straight onto `/cohorts` — waits on a sky that is already
 * interactive instead of on a frozen window.
 */
export function useProgramsWarm(): boolean {
  return useSyncExternalStore(subscribe, () => ready);
}

let ready = false;
const listeners = new Set<() => void>();
function subscribe(listener: () => void): () => void {
  listeners.add(listener);
  return () => listeners.delete(listener);
}

/** Held for the life of the page, per renderer — the references ARE the fix. */
const kept = new WeakMap<THREE.WebGLRenderer, THREE.Scene>();

function warm(gl: THREE.WebGLRenderer, camera: THREE.Camera): void {
  if (kept.has(gl)) return;
  const scene = buildWarmScene();
  kept.set(gl, scene);

  const done = () => {
    ready = true;
    for (const listener of listeners) listener();
  };
  // A failed warm-up must never leave the browser stuck on its stand-ins: the
  // worst case is the stall this module exists to remove, which is where the
  // app already was.
  gl.compileAsync(scene, camera).then(done, (err: unknown) => {
    console.warn("shader warm-up failed; programs will compile on first use", err);
    done();
  });
}

/**
 * One object per program, of the same KIND as the one that will be drawn —
 * `Mesh` vs `Points` and the geometry's attributes both reach the program key.
 * Uniform values are never uploaded (`compile` links, it does not draw), but
 * the declarations are complete so that a future three which validates them
 * has nothing to object to.
 */
function buildWarmScene(): THREE.Scene {
  const scene = new THREE.Scene();
  const colour = () => ({ value: new THREE.Color() });
  const vector = () => ({ value: new THREE.Vector3() });

  const surface = new THREE.ShaderMaterial({
    ...PLANET_LAYERS.surface,
    uniforms: {
      uTime: { value: 0 },
      uSeed: { value: 0 },
      uType: { value: 0 },
      uDeep: colour(),
      uEdge: colour(),
      uCore: colour(),
      uPeak: colour(),
      uAccent: colour(),
      uMineral: colour(),
      uLight: vector(),
      uLiveliness: { value: 0 },
    },
  });
  const atmosphere = new THREE.ShaderMaterial({
    ...PLANET_LAYERS.atmosphere,
    uniforms: { uAtmosphere: colour(), uLight: vector(), uStrength: { value: 0 } },
  });
  const ring = new THREE.ShaderMaterial({
    ...PLANET_LAYERS.ring,
    uniforms: {
      uCore: colour(),
      uAccent: colour(),
      uDeep: colour(),
      uLight: vector(),
      uCentre: vector(),
      uSeed: { value: 0 },
      uRadius: { value: 1 },
    },
  });
  const debris = new THREE.ShaderMaterial({
    ...PLANET_LAYERS.debris,
    uniforms: { uColour: colour(), uPixelRatio: { value: 1 } },
  });

  const grains = new THREE.BufferGeometry();
  grains.setAttribute("position", new THREE.BufferAttribute(new Float32Array(3), 3));
  grains.setAttribute("aSize", new THREE.BufferAttribute(new Float32Array(1), 1));
  grains.setAttribute("aBright", new THREE.BufferAttribute(new Float32Array(1), 1));

  scene.add(
    new THREE.Mesh(PLANET_SPHERE, surface),
    new THREE.Mesh(ATMOSPHERE_SPHERE, atmosphere),
    new THREE.Mesh(new THREE.RingGeometry(1, 2, 8), ring),
    new THREE.Points(grains, debris),
    new THREE.Mesh(SHIP_GEOMETRY.fuselage, createHullMaterial(vector(), 1)),
  );
  return scene;
}
