import pytest

from vyra.core.mapping import Region, RegionMapper, region_from_points


def test_region_rejects_inverted_bounds():
    with pytest.raises(ValueError):
        Region(x0=0.6, y0=0.1, x1=0.4, y1=0.9)
    with pytest.raises(ValueError):
        Region(x0=-0.1, y0=0.1, x1=0.5, y1=0.9)


def test_region_geometry():
    region = Region(0.2, 0.2, 0.8, 0.8)
    assert region.width == pytest.approx(0.6)
    assert region.height == pytest.approx(0.6)
    assert region.as_tuple() == (0.2, 0.2, 0.8, 0.8)


def test_center_of_the_region_maps_to_the_center_of_the_screen():
    mapper = RegionMapper(1920, 1080, Region(0.2, 0.2, 0.8, 0.8), mirror=False)
    x, y = mapper.map(0.5, 0.5)
    assert abs(x - 960) <= 1
    assert abs(y - 540) <= 1


def test_mirroring_flips_the_horizontal_axis():
    plain = RegionMapper(1920, 1080, mirror=False)
    mirrored = RegionMapper(1920, 1080, mirror=True)

    left = plain.map(0.2, 0.5)[0]
    mirrored_left = mirrored.map(0.2, 0.5)[0]
    assert left < mirrored_left
    assert left + mirrored_left == 1919


def test_points_outside_the_region_are_clamped_to_the_edges():
    mapper = RegionMapper(1920, 1080, Region(0.2, 0.2, 0.8, 0.8), mirror=False)
    assert mapper.map(0.0, 0.0) == (0, 0)
    assert mapper.map(1.0, 1.0) == (1919, 1079)


def test_map_rejects_a_bad_screen_size():
    with pytest.raises(ValueError):
        RegionMapper(0, 1080)


def test_region_from_points_brackets_the_samples():
    region = region_from_points([(0.3, 0.3), (0.7, 0.7)], margin=0.05)
    assert region.x0 == pytest.approx(0.25)
    assert region.x1 == pytest.approx(0.75)


def test_region_from_points_enforces_a_minimum_span():
    region = region_from_points([(0.50, 0.50), (0.51, 0.51)], margin=0.0)
    assert region.width >= 0.2 - 1e-9
    assert region.height >= 0.2 - 1e-9


def test_region_from_points_stays_inside_the_frame():
    region = region_from_points([(0.0, 0.0), (1.0, 1.0)], margin=0.1)
    assert 0.0 <= region.x0 and region.x1 <= 1.0
    assert 0.0 <= region.y0 and region.y1 <= 1.0


def test_region_from_points_needs_two_samples():
    with pytest.raises(ValueError):
        region_from_points([(0.5, 0.5)])


def test_contains_respects_mirroring():
    mapper = RegionMapper(100, 100, Region(0.2, 0.2, 0.8, 0.8), mirror=True)
    assert mapper.contains(0.2, 0.5)
    assert not mapper.contains(0.9, 0.5)
