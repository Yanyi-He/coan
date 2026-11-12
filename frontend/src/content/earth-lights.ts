/**
 * The world at night for the home page map (components/home/EarthLights.tsx).
 *
 * Land: a dotted grid every 1.25° of latitude, with about 1.25° between dots along each row, from
 * 78°N to 56°S, sampled with global-land-mask (MIT; mask derived from NOAA GLOBE, public domain).
 * Lights: populations of the 12,000+ cities over 50,000 people from GeoNames (CC BY 4.0, via
 * geonamescache), summed per land dot on a log scale from 0 (dark) to 15.
 *
 * Binary layout, zlib-compressed then base64: uint16 row count; one uint16 dot count per row;
 * a land bitmask over every dot (LSB first); then one 4-bit light level per land dot.
 * Regenerate with scripts/earth-lights.py.
 */
export const EARTH_TOP = 78;
export const EARTH_STEP = 1.25;

export const EARTH_LIGHTS =
  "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" +
  "yq6c8+IqWkoQqjmaUQ+PlK6RMAcFg6n/CygDfak=";
