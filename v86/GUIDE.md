# SolarLab 0.8.6-dev • Textured ground
Private experimental arm. Open SolarLab-Studio.html offline and press Ground. Use URDF-rolling.mp4 for the 12 second Isaac RTX movie. The rover camera still is at the 0.6 m mount with a slight downward viewing angle. All stills use the same pose and manual exposure within each pair. No visible desktop test was requested.

On the ZBOX desktop in /home/aymnmohd/Desktop/SolarLab-72h/SolarLab run

    bash studio/isaac-gui.sh --ground textured --terrain rolling
    bash studio/isaac-gui.sh --ground plain --terrain flat
    bash studio/isaac-dust.sh --ground textured --rocks

Default ground is plain. The no-argument legacy GUI remains available. The new viewer uses the site's time-sampled kinematic route and the original four-wheel URDF. The dust viewer moves the same URDF on a flat out-and-back path. Neither changes PhysX colliders. The generated lane marks are static. The live Studio map is a downsampled preview for the default geometry, with seed 100 fallback beyond 100 and 101.

The 44 m atlas uses metre-based world UVs, seeded rotation and blending of two scales of each CC0 source, with normal and roughness maps, lane masks, gravel around equipment and procedural ripple modulation. The ground apron is continuous under the streamed USD payloads. It stays resident. UVs for the contact surface are independent of equipment residency. Converted URDF outputs use isolated directories under runs/v86. Experimental data and captures stay under data/v86. Use v86/atlas.py 100 101 only with fresh destinations. App startup is excluded from frame timing, which includes two 320 × 240 cameras, depth, masks and disk writes. Peak device-wide memory is sampled at 250 ms on a 4070 Laptop. These are new short ORB-SLAM3 forward RGB-D trials. A single repeat per layout cannot establish significance. Keep them separate from earlier profiles.
