(function () {
  "use strict";
  var config = FESILENT_HYBRID_QA_CONFIG;
  var qaDocument = null;

  function fail(message) { throw new Error(message); }
  function file(path) { return new File(String(path)); }
  function findTargetDocument(name) {
    var found = null, count = 0;
    for (var index = 0; index < app.documents.length; index += 1) {
      if (app.documents[index].name === name) { found = app.documents[index]; count += 1; }
    }
    if (count !== 1) fail("TARGET_DOCUMENT_IDENTITY_ERROR:" + name + ":count=" + count);
    return found;
  }
  function findGroup(document, name) {
    for (var index = 0; index < document.groupItems.length; index += 1) {
      try { if (document.groupItems[index].name === name) return document.groupItems[index]; } catch (ignored) {}
    }
    return null;
  }
  function skipped(name, names) {
    for (var index = 0; index < names.length; index += 1) if (names[index] === name) return true;
    return false;
  }
  function duplicateInto(source, destination, destinationLayer) {
    try { return source.duplicate(destination, ElementPlacement.PLACEATEND); }
    catch (crossDocumentGroupError) {
      var copy = source.duplicate(destinationLayer, ElementPlacement.PLACEATEND);
      copy.move(destination, ElementPlacement.PLACEATEND);
      return copy;
    }
  }
  function copyDirectChildren(sourceRoot, wrapper, layer, skipNames) {
    var collections = [sourceRoot.groupItems, sourceRoot.compoundPathItems, sourceRoot.pathItems, sourceRoot.textFrames];
    var copied = 0;
    for (var collectionIndex = 0; collectionIndex < collections.length; collectionIndex += 1) {
      var collection = collections[collectionIndex];
      for (var index = 0; index < collection.length; index += 1) {
        var item = collection[index];
        if (skipped(String(item.name || ""), skipNames)) continue;
        duplicateInto(item, wrapper, layer);
        copied += 1;
      }
    }
    return copied;
  }
  function normalizeRoot(sourceDocument, spec, index) {
    var sourceRoot = findGroup(sourceDocument, spec.root_name);
    if (!sourceRoot) fail("HYBRID_ROOT_MISSING:" + spec.root_name);
    var layer = qaDocument.layers[0];
    var wrapper = layer.groupItems.add();
    wrapper.name = "FESILENT_HYBRID_QA_ROOT_" + index;
    var copied = copyDirectChildren(sourceRoot, wrapper, layer, spec.skip_group_names || []);
    if (copied < 1) fail("HYBRID_ROOT_EMPTY:" + spec.root_name);
    var transform = spec.transform;
    var scale = Number(transform.scale);
    if (!(scale > 0)) fail("HYBRID_SCALE_INVALID:" + spec.root_name);
    var left = Number(transform.originLeft);
    var top = Number(transform.originTop);
    var anchor = wrapper.pathItems.rectangle(top, left, Number(config.width) * scale, Number(config.height) * scale);
    anchor.filled = false; anchor.stroked = false; anchor.name = "FESILENT_HYBRID_QA_ANCHOR";
    var inverse = 100 / scale;
    wrapper.resize(inverse, inverse, true, true, true, true, inverse, Transformation.TOPLEFT);
    wrapper.position = [0, Number(config.height)];
    anchor.remove();
    wrapper.zOrder(ZOrderMethod.BRINGTOFRONT);
    return copied;
  }
  function exportPng(document, path) {
    var options = new ExportOptionsPNG24();
    options.antiAliasing = true; options.transparency = true; options.artBoardClipping = true;
    options.horizontalScale = 100; options.verticalScale = 100;
    document.exportFile(file(path), ExportType.PNG24, options);
  }
  function finalizeAttribution(target) {
    var attribution = findGroup(target, config.attribution_group_name);
    if (!attribution) fail("HYBRID_ATTRIBUTION_MISSING:" + config.attribution_group_name);
    var count = 0;
    for (var index = 0; index < target.groupItems.length; index += 1) {
      try { if (target.groupItems[index].name === config.attribution_group_name) count += 1; } catch (ignored) {}
    }
    if (count !== 1) fail("HYBRID_ATTRIBUTION_COUNT:" + count);
    var frontRoot = findGroup(target, config.roots[config.roots.length - 1].root_name);
    if (!frontRoot || !frontRoot.parent || frontRoot.parent.typename !== "Layer") fail("HYBRID_TARGET_LAYER_MISSING");
    if (attribution.parent !== frontRoot.parent) attribution.move(frontRoot.parent, ElementPlacement.PLACEATEND);
    attribution.zOrder(ZOrderMethod.BRINGTOFRONT);
    target.saveAs(file(config.output_ai), new IllustratorSaveOptions());
  }

  try {
    var target = findTargetDocument(config.target_document_name);
    finalizeAttribution(target);
    qaDocument = app.documents.add(DocumentColorSpace.RGB, Number(config.width), Number(config.height));
    qaDocument.artboards[0].artboardRect = [0, Number(config.height), Number(config.width), 0];
    var counts = [];
    for (var rootIndex = 0; rootIndex < config.roots.length; rootIndex += 1) counts.push(normalizeRoot(target, config.roots[rootIndex], rootIndex));
    exportPng(qaDocument, config.output_png);
    qaDocument.close(SaveOptions.DONOTSAVECHANGES); qaDocument = null;
    target.activate();
    return "OK|roots=" + counts.length + "|copied=" + counts.join(",");
  } catch (error) {
    try { if (qaDocument) qaDocument.close(SaveOptions.DONOTSAVECHANGES); } catch (ignoredClose) {}
    return "ERROR|" + error.message + "|line=" + error.line;
  }
})();
