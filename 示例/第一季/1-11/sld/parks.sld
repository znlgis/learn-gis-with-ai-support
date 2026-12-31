<?xml version="1.0" encoding="UTF-8"?>
<StyledLayerDescriptor version="1.0.0"
  xmlns="http://www.opengis.net/sld"
  xmlns:ogc="http://www.opengis.net/ogc"
  xmlns:xlink="http://www.w3.org/1999/xlink">
  <NamedLayer>
    <Name>parks</Name>
    <UserStyle>
      <Title>Parks Orange</Title>
      <Abstract>成都公园：暖橙填充、深棕描边（1-11）</Abstract>
      <FeatureTypeStyle>
        <Rule>
          <Name>parks</Name>
          <Title>Parks</Title>
          <PolygonSymbolizer>
            <Fill>
              <CssParameter name="fill">#f59e0b</CssParameter>
              <CssParameter name="fill-opacity">0.75</CssParameter>
            </Fill>
            <Stroke>
              <CssParameter name="stroke">#92400e</CssParameter>
              <CssParameter name="stroke-width">1.5</CssParameter>
            </Stroke>
          </PolygonSymbolizer>
        </Rule>
      </FeatureTypeStyle>
    </UserStyle>
  </NamedLayer>
</StyledLayerDescriptor>
