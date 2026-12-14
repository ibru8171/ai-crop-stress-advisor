// Google Earth Engine (code.earthengine.google.com): export real Sentinel-2 NDVI for your plots.
// Paste this script, edit the plots and dates, press Run, then start the export in the Tasks tab.
// The CSV it writes (plot_id, date, mean) can be uploaded straight into the app.

var plots = ee.FeatureCollection([
  ee.Feature(ee.Geometry.Point([75.85, 30.90]).buffer(40), {plot_id: 'PB-01'}),
  ee.Feature(ee.Geometry.Point([79.14, 10.79]).buffer(40), {plot_id: 'TN-02'})
  // ... one line per plot; use ee.Geometry.Polygon for exact field boundaries
]);

var ndvi = ee.ImageCollection('COPERNICUS/S2_SR_HARMONIZED')
  .filterBounds(plots)
  .filterDate('2026-07-01', '2026-12-31')
  .filter(ee.Filter.lt('CLOUDY_PIXEL_PERCENTAGE', 60))
  .map(function (img) {
    var scl = img.select('SCL');  // scene classification: drop cloud shadow, clouds and cirrus
    var clear = scl.neq(3).and(scl.neq(8)).and(scl.neq(9)).and(scl.neq(10));
    return img.normalizedDifference(['B8', 'B4']).rename('ndvi').updateMask(clear)
      .copyProperties(img, ['system:time_start']);
  });

var table = ndvi.map(function (img) {
  return img.reduceRegions({collection: plots, reducer: ee.Reducer.mean(), scale: 10})
    .map(function (f) { return f.set('date', ee.Date(img.get('system:time_start')).format('YYYY-MM-dd')); });
}).flatten().filter(ee.Filter.notNull(['mean']));

Export.table.toDrive({collection: table, description: 'ndvi_export', fileFormat: 'CSV',
                      selectors: ['plot_id', 'date', 'mean']});
