from spatiotemporal_climate_model.shadow_map.shadow_visualization import (
    animate_shadows,
    plot_shadows,
)
from tests.sun_positions import MAGDEBURG_SEASONAL


def test_plot_shadows_writes_png(buildings_gdf, tmp_path):
    out = tmp_path / "shadows.png"
    path = plot_shadows(buildings_gdf, az_deg=90, alt_deg=45, output_path=out)
    assert path.exists()
    assert path.stat().st_size > 0


def test_animate_shadows_writes_gif(buildings_gdf, tmp_path):
    positions = [(az, alt) for _, az, alt in MAGDEBURG_SEASONAL]
    labels = [name for name, _, _ in MAGDEBURG_SEASONAL]
    out = tmp_path / "shadows.gif"
    path = animate_shadows(
        buildings_gdf,
        sun_positions=positions,
        output_path=out,
        labels=labels,
        interval_ms=200,
    )
    assert path.exists()
    assert path.stat().st_size > 0
