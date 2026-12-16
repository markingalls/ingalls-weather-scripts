# ECMWF run comparison

Side-by-side graphic of successive ECMWF runs for one valid time, built from
SatelliteWx "ECMWF PRECIP TYPE" screenshots.

1. Save the SatelliteWx PNGs into `input/` with their original names
   (`IFS_prcp_type_mslp_ctr_tmp_850_ctr_YYYYMMDD_HH00_fNNN.png`). Init and
   lead come from the filename; all files must share one valid time.
2. `bash setup.sh` (first time), then
   `python build_graphic.py --title "Your headline"`.
3. Output: `output/ecmwf_runs_valid_YYYYMMDD_HHMMPT.png`.

Every panel gets the same crop (`CROP_BOX`, centered on the Tri-Cities),
panels run oldest to newest, and each is captioned `ECMWF Init: YYYY-MM-DD HHz`.
The subtitle gives the valid time in Pacific time (24-hour). Because the crop
removes SatelliteWx's watermark and colorbar, the footer credits SatelliteWx
and ECMWF (CC BY 4.0) and redraws a precip-type key.
