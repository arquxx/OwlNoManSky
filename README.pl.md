# OwlNoManSky (Polski)

**Menedżer modów No Man's Sky, Studio MXML, kopie zapasowe zapisów i pakiet Vulkan** (Windows oraz Linux / Steam Deck).

Zbudowany w Python 3.12, PyQt6 i Pillow — bez telemetrii, open source, lokalny.

## Najważniejsze funkcje

- **Nowoczesny menedżer modów (NMS 5.50+ Worlds Part II):** zarządza folderami modów i plikami `.pak` w `GAMEDATA/MODS/`, edytuje `GCMODSETTINGS.MXML`, wykrywa konflikty plików i migruje stary układ `PCBANKS/MODS`.
- **Przeglądarka Nexus Mods i Kolekcje:** wyszukiwanie, sortowanie, przegląd kolekcji i pobieranie (opcjonalny klucz API Premium).
- **Studio grafiki (`TKGRAPHICSSETTINGS.MXML`):** edytor wizualny, auto-dobór wątków CPU, 5 presetów (w tym Steam Deck 45 FPS) z podglądem różnic i automatyczną kopią zapasową.
- **Kopie zapasowe zapisów:** wykrywa zapisy Steam, GOG, Game Pass i Proton; kopie ZIP jednym kliknięciem oraz bezpieczne przywracanie.
- **Vulkan Crash Guard:** diagnozuje awarie `NMS.exe`, konflikty Dozen/dzn, OOM VRAM, nakładki (RTSS/Discord/AMD) i pozwala izolować mody (Bisect Half / 0-Mod Baseline).
- **Optymalizatory Windows i Linux / Steam Deck:** audyt BIOS/XMP/ReBAR, czyszczenie RAM i cache shaderów Vulkan, gotowe opcje startowe Steam dla AppID `275850`.
- **Galeria zdjęć i narzędzia towarzyszące:** MBINCompiler, AMUMSS, NomNom Save Editor, RTX 210 MHz Fix, NVIDIA Profile Inspector.

## Uruchomienie

- **Windows:** `launch_owlnomanssky.bat`
- **Linux / Steam Deck:** `./launch_linux.sh` lub instalator `.run` z zakładki Releases.

Licencja: MIT ([LICENSE](LICENSE)).
