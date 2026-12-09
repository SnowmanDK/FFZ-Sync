from setuptools import setup, find_packages

setup(
    name="FFZSync",
    version="1.5.0b22.dev22",
    author="SnowmanDK",
    description="Filament preset synchronization for Zmod-enabled Flashforge printers",
    url="https://github.com/SnowmanDK/FFZ-Sync",
    license="GPL-3.0-only",
    packages=find_packages(),
    include_package_data=True,
    package_data={"FFZSync": ["config.json", "ui.html"]},
    python_requires=">=3.8"
)
