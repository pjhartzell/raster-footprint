from typing import Any, Optional, Union

import numpy as np
import rasterio.features
from affine import Affine
from numpy import typing as npt
from shapely import unary_union
from shapely.geometry import shape
from shapely.geometry.multipolygon import MultiPolygon
from shapely.geometry.polygon import Polygon, orient


def _combine_masks(masks: npt.NDArray[Any]) -> npt.NDArray[np.uint8]:
    """A pixel is valid if any band is valid, regardless of the band count."""
    return np.any(masks, axis=0).astype(np.uint8) * 255


def create_mask(
    data_array: npt.NDArray[Any], *, nodata: Optional[Union[int, float]] = None
) -> npt.NDArray[np.uint8]:
    """Produces a mask of valid data locations in a NumPy array.

    Locations where all bands match the given ``nodata`` value are set to 0.
    All other locations are set to 255. If ``nodata`` is not provided, all
    locations are set to 255.

    Args:
        data_array (numpy.NDArray[Any]): A NumPy 2D or 3D array of raster data.
        nodata (Optional[Union[int, float]]): The nodata value. If not
            provided, all array locations are set to 255. Defaults to ``None``.

    Returns:
        numpy.NDArray[numpy.uint8]: A 2D NumPy array containing 0s and 255s for
        nodata/data pixels.
    """
    if nodata is None:
        return np.full(data_array.shape[-2:], fill_value=255, dtype=np.uint8)
    if data_array.ndim == 2:
        data_array = data_array[np.newaxis, :]
    if np.isnan(nodata):
        valid = ~np.isnan(data_array)
    else:
        valid = data_array != nodata
    return _combine_masks(valid)


def get_mask_geometry(
    mask: npt.NDArray[np.uint8],
    *,
    transform: Affine = Affine(1, 0, 0, 0, 1, 0),
    convex_hull: bool = False,
    holes: bool = False,
) -> Optional[Union[Polygon, MultiPolygon]]:
    """Creates a polygon or multipolygon surrounding valid data pixels.

    Polygons are created around each contiguous region of valid data pixels
    in the given ``mask``, where a valid data pixel has a value of 255.

    Args:
        mask (numpy.NDArray[numpy.uint8]): A 2D NumPy array containing 0s and 255s
            for nodata/data (invalid/valid) pixels.
        transform (Affine): An :class:`affine.Affine` object defining
            the affine transformation from pixel coordinates to a desired
            coordinate system. Defaults to an identity transform, which returns
            polygons based on pixel coordinates.
        convex_hull (bool): Whether to return the convex hull of the created
            polygons. Defaults to False.
        holes (bool): Whether to include holes in the created polygons. Has
            no effect if ``convex_hull`` is True. Defaults to False.

    Returns:
        Optional[Union[Polygon, MultiPolygon]: A polygon or multipolygon
        enclosing valid data pixels in the given ``mask``. The polygon vertex
        coordinates are transformed according to the given ``transform``.
    """
    polygons = [
        shape(polygon_dict)
        for polygon_dict, region_value in rasterio.features.shapes(
            mask, transform=transform
        )
        if region_value == 255
    ]

    if not polygons:
        return None

    if not holes and not convex_hull:
        polygons = [Polygon(poly.exterior.coords) for poly in polygons]
        unioned_polygons = unary_union(polygons)
        if isinstance(unioned_polygons, Polygon):
            polygons = [unioned_polygons]
        else:
            polygons = list(unioned_polygons.geoms)

    polygons = [orient(poly) for poly in polygons]

    if len(polygons) == 1:
        geometry = polygons[0]
    else:
        geometry = MultiPolygon(polygons)

    if convex_hull:
        geometry = orient(geometry.convex_hull)

    return geometry
