# Family setup artwork

Assets:
- `android/app/src/main/res/drawable-nodpi/family_scene.png`
- `android/app/src/main/res/drawable-nodpi/place_regular.png`
- `android/app/src/main/res/drawable-nodpi/family_home.png`
- `android/app/src/main/res/drawable-nodpi/family_work.png`

Created using built-in imagegen. The background, Home and Work icons use `docs/design/family-setup.png` as their edit reference. Text, feature cards, pagination and Continue are native Compose elements. The feature cards explain later setup steps; they are not buttons. Pagination follows the current onboarding slide count. System Back still returns to the preceding slide.

## Background prompt

Home icon prompt: Use case: precise-object-edit. Extract/recreate ONLY the small Home card illustration from the supplied family setup reference: a friendly cream house with orange roof, orange rounded door, green shrubs, sitting over a very pale lavender circle. Output one centered square icon with genuinely transparent space outside the illustration. Match original soft painted vector-like style and colors, crisp high-quality edges for a 62dp UI icon. Fill 90 percent of the square. No text, no cards, no other scene, no UI or shadow outside circle.

Work icon prompt: Use case: precise-object-edit. Extract/recreate ONLY the small Work card illustration from the supplied family setup reference: a friendly royal blue briefcase with rounded blue handle, lighter blue flap and small golden clasp, sitting over a very pale blue circle. Output one centered square icon with genuinely transparent space outside the illustration. Match original soft painted vector-like style and colors, crisp high-quality edges for a 62dp UI icon. Fill 90 percent of the square. No text, no cards, no other scene, no UI or shadow outside circle.

Background prompt follows.

Use case: precise-object-edit. Asset type: full-screen Android onboarding illustration background. Edit target: supplied family setup reference. Produce a portrait background with inner viewport aspect ratio 880:1624. Remove outer blue phone mockup frame and rounded corners; extend interior to rectangular edges. Remove ALL text, Ride Saathi brand including car glyph and sun, status icons/time, all three feature cards including their icons and shadows, pagination dots, and Continue button including shadow. Reconstruct empty warm ivory background in removed areas. Preserve the reference daughter in orange helping elderly mother in cream sari and green blouse with smartphone, smiling faces, sofa, plant, window and city, clouds and top corner foliage. Preserve their positions: heads begin around 35 percent down, bodies end around 61 percent; cream curved foreground begins at 61 percent. Upper center 8 to 34 percent stays empty cream for native logo and heading. Bottom 38 percent stays entirely empty warm cream for native feature cards and controls. Keep illustration identity, original gentle colors and soft vector-like painted style as closely as possible. No letters, text, branding, icons, UI controls, device frame or watermark. This is an app background asset, not a screenshot.

## Regular places icon prompt

Asset type: small onboarding feature icon, transparent background. A friendly polished soft vector-like painted illustration of a red location pin floating above a tiny pastel blue and lavender city skyline, leafy green trees on either side, sitting in a very pale lavender circular disc. Front view, simple chunky shapes with soft gradients, rounded forms. Warm approachable Indian family ride-booking app palette. Centered square composition, no text, no border, no shadow outside the circular disc. Only the circle and scene; area outside the circle genuinely transparent. Designed to remain readable at 60dp.
