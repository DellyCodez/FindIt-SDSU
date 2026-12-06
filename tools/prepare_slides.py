"""Turn our screenshots and sample pictures into JPEGs that work in PowerPoint."""

from PIL import Image

from app.storage import PROJECT_ROOT


def main():
    static = PROJECT_ROOT / "app" / "static"
    target = PROJECT_ROOT / "build" / "slide-images"
    target.mkdir(parents=True, exist_ok=True)
    files = {name: static / "images" / f"{name}.webp" for name in ("bottle", "campus")}
    for name in ("browse", "tracking-mobile", "analytics"):
        files[name] = static / "project" / "phase2" / f"{name}.webp"
    for name, path in files.items():
        with Image.open(path) as picture:
            picture.convert("RGB").save(target / f"{name}.jpg", quality=91, optimize=True)


if __name__ == "__main__":
    main()
