(function () {
  var config = FESILENT_REFERENCE_CONFIG;

  function fail(message) { throw new Error(message); }
  function file(path) { return new File(path); }
  function readText(path) {
    var handle = file(path);
    if (!handle.exists) fail("Missing file: " + path);
    handle.encoding = "UTF-8";
    if (!handle.open("r")) fail("Cannot open file: " + path);
    var value = handle.read();
    handle.close();
    if (value.length && value.charCodeAt(0) === 65279) value = value.substring(1);
    return value;
  }
  function writeText(path, value) {
    var handle = file(path);
    handle.encoding = "UTF-8";
    if (!handle.open("w")) fail("Cannot write file: " + path);
    handle.write(value);
    handle.close();
  }
  function jsonParse(source) {
    var text = String(source), index = 0;
    function error(message) { throw new Error("Invalid JSON at " + index + ": " + message); }
    function space() { while (index < text.length && /[\x20\x09\x0a\x0d]/.test(text.charAt(index))) index += 1; }
    function stringValue() {
      var result = "", character, escape, hex;
      if (text.charAt(index) !== '"') error("expected string");
      index += 1;
      while (index < text.length) {
        character = text.charAt(index++);
        if (character === '"') return result;
        if (character === "\\") {
          if (index >= text.length) error("unterminated escape");
          escape = text.charAt(index++);
          if (escape === '"' || escape === "\\" || escape === "/") result += escape;
          else if (escape === "b") result += "\b";
          else if (escape === "f") result += "\f";
          else if (escape === "n") result += "\n";
          else if (escape === "r") result += "\r";
          else if (escape === "t") result += "\t";
          else if (escape === "u") { hex = text.substr(index, 4); if (!/^[0-9a-fA-F]{4}$/.test(hex)) error("invalid unicode escape"); result += String.fromCharCode(parseInt(hex, 16)); index += 4; }
          else error("invalid escape");
        } else { if (character.charCodeAt(0) < 32) error("control character in string"); result += character; }
      }
      error("unterminated string");
    }
    function value() {
      space(); var character = text.charAt(index), result, key, start, numberText;
      if (character === '"') return stringValue();
      if (character === "{") {
        result = {}; index += 1; space(); if (text.charAt(index) === "}") { index += 1; return result; }
        while (true) { space(); key = stringValue(); space(); if (text.charAt(index++) !== ":") error("expected colon"); result[key] = value(); space(); character = text.charAt(index++); if (character === "}") return result; if (character !== ",") error("expected comma or object end"); }
      }
      if (character === "[") {
        result = []; index += 1; space(); if (text.charAt(index) === "]") { index += 1; return result; }
        while (true) { result.push(value()); space(); character = text.charAt(index++); if (character === "]") return result; if (character !== ",") error("expected comma or array end"); }
      }
      if (text.substr(index, 4) === "true") { index += 4; return true; }
      if (text.substr(index, 5) === "false") { index += 5; return false; }
      if (text.substr(index, 4) === "null") { index += 4; return null; }
      start = index; if (text.charAt(index) === "-") index += 1;
      if (text.charAt(index) === "0") index += 1;
      else { if (!/[1-9]/.test(text.charAt(index))) error("expected value"); while (/[0-9]/.test(text.charAt(index))) index += 1; }
      if (text.charAt(index) === ".") { index += 1; if (!/[0-9]/.test(text.charAt(index))) error("invalid number"); while (/[0-9]/.test(text.charAt(index))) index += 1; }
      if (/e/i.test(text.charAt(index))) { index += 1; if (/[+-]/.test(text.charAt(index))) index += 1; if (!/[0-9]/.test(text.charAt(index))) error("invalid exponent"); while (/[0-9]/.test(text.charAt(index))) index += 1; }
      numberText = text.substring(start, index); result = Number(numberText); if (!isFinite(result)) error("invalid number"); return result;
    }
    var result = value(); space(); if (index !== text.length) error("trailing content"); return result;
  }
  function jsonQuote(value) {
    var text = String(value);
    var result = '"';
    for (var index = 0; index < text.length; index += 1) {
      var code = text.charCodeAt(index);
      var character = text.charAt(index);
      if (character === '"') result += '\\"';
      else if (character === '\\') result += '\\\\';
      else if (character === '\b') result += '\\b';
      else if (character === '\f') result += '\\f';
      else if (character === '\n') result += '\\n';
      else if (character === '\r') result += '\\r';
      else if (character === '\t') result += '\\t';
      else if (code < 32 || code > 126) result += '\\u' + ('0000' + code.toString(16)).slice(-4);
      else result += character;
    }
    return result + '"';
  }
  function jsonStringify(value) {
    if (value === null || value === undefined) return 'null';
    if (typeof value === 'string') return jsonQuote(value);
    if (typeof value === 'number') return isFinite(value) ? String(value) : 'null';
    if (typeof value === 'boolean') return value ? 'true' : 'false';
    if (value instanceof Array) {
      var entries = [];
      for (var arrayIndex = 0; arrayIndex < value.length; arrayIndex += 1) entries.push(jsonStringify(value[arrayIndex]));
      return '[' + entries.join(',') + ']';
    }
    var properties = [];
    for (var key in value) if (value.hasOwnProperty(key)) properties.push(jsonQuote(key) + ':' + jsonStringify(value[key]));
    return '{' + properties.join(',') + '}';
  }
  function parseJson(path) { return jsonParse(readText(path)); }
  function rgb(hex) {
    var value = String(hex || "#000000").replace("#", "");
    if (value.length === 3) value = value.charAt(0) + value.charAt(0) + value.charAt(1) + value.charAt(1) + value.charAt(2) + value.charAt(2);
    if (!/^[0-9a-fA-F]{6}$/.test(value)) fail("Unsupported RGB color: " + hex);
    var color = new RGBColor();
    color.red = parseInt(value.substring(0, 2), 16);
    color.green = parseInt(value.substring(2, 4), 16);
    color.blue = parseInt(value.substring(4, 6), 16);
    return color;
  }
  function findDocument(name) {
    for (var index = 0; index < app.documents.length; index += 1) {
      if (app.documents[index].name === name) return app.documents[index];
    }
    return null;
  }
  function findNamed(collection, name) {
    for (var index = 0; index < collection.length; index += 1) {
      try { if (collection[index].name === name) return collection[index]; } catch (ignored) {}
    }
    return null;
  }
  function normalizedContent(value) { return String(value || "").replace(/\n/g, "\r"); }
  function fontStyleMatches(candidate, weight, style) {
    var name = String(candidate.style || candidate.name || "").toLowerCase();
    var wantsBold = String(weight || "normal").toLowerCase().indexOf("bold") >= 0 || parseInt(weight, 10) >= 600;
    var wantsItalic = /italic|oblique/.test(String(style || "normal").toLowerCase());
    var hasBold = name.indexOf("bold") >= 0;
    var hasItalic = /italic|oblique/.test(name);
    return wantsBold === hasBold && wantsItalic === hasItalic;
  }
  function resolveFontStrict(run) {
    var postscript = String(run.font_postscript_name || "");
    if (postscript) {
      try { return app.textFonts.getByName(postscript); } catch (ignoredPostscript) {}
      fail("Required font is missing: " + postscript);
    }
    var family = String(run.font_family || "");
    if (!family) fail("Every text run requires font_family or font_postscript_name");
    for (var index = 0; index < app.textFonts.length; index += 1) {
      var candidate = app.textFonts[index];
      try {
        if (String(candidate.family || "").toLowerCase() !== family.toLowerCase()) continue;
        if (fontStyleMatches(candidate, run.font_weight, run.font_style)) return candidate;
      } catch (ignoredCandidate) {}
    }
    fail("Required font family/style is missing: " + family + " / " + (run.font_weight || "normal") + " / " + (run.font_style || "normal"));
  }
  function coordinate(value, normalized, extent) { return normalized ? Number(value) * extent : Number(value); }
  function manifestRuns(element) {
    if (element.runs && element.runs.length) return element.runs;
    return [{
      content: element.content || "",
      font_family: element.font_family || "Arial",
      font_postscript_name: element.font_postscript_name || "",
      font_size: element.font_size || 12,
      font_weight: element.font_weight || "normal",
      font_style: element.font_style || "normal",
      baselineShift: element.baselineShift || element.baseline_shift || 0,
      horizontalScale: element.horizontalScale || element.horizontal_scale || 100,
      verticalScale: element.verticalScale || element.vertical_scale || 100,
      fill: element.fill || "#000000",
      tracking: element.tracking || 0,
      opacity: element.opacity === undefined ? 1 : element.opacity
    }];
  }
  function createTextFrame(document, root, element, width, height) {
    var normalized = String(element.coordinate_space || "pixel") === "normalized";
    var x = coordinate(element.x, normalized, width);
    var y = coordinate(element.y, normalized, height);
    var runs = manifestRuns(element);
    var content = "";
    for (var runIndex = 0; runIndex < runs.length; runIndex += 1) content += normalizedContent(runs[runIndex].content);
    var frame = document.textFrames.pointText([x, height - y]);
    frame.contents = content;
    frame.name = "FESILENT_TEXT_" + element.id;
    var cursor = 0;
    for (var runIndex2 = 0; runIndex2 < runs.length; runIndex2 += 1) {
      var run = runs[runIndex2];
      var runContent = normalizedContent(run.content);
      var runFont = resolveFontStrict(run);
      for (var charIndex = 0; charIndex < runContent.length; charIndex += 1) {
        var character = frame.characters[cursor + charIndex];
        var attributes = character.characterAttributes;
        attributes.textFont = runFont;
        attributes.size = Number(run.font_size || element.font_size || 12);
        attributes.fillColor = rgb(run.fill || element.fill || "#000000");
        attributes.baselineShift = Number(run.baselineShift === undefined ? (run.baseline_shift || 0) : run.baselineShift);
        attributes.horizontalScale = Number(run.horizontalScale === undefined ? (run.horizontal_scale || 100) : run.horizontalScale);
        attributes.verticalScale = Number(run.verticalScale === undefined ? (run.vertical_scale || 100) : run.verticalScale);
        attributes.tracking = Number(run.tracking || 0);
      }
      cursor += runContent.length;
    }
    var anchor = String(element.text_anchor || "start");
    if (anchor === "middle") frame.paragraphs[0].paragraphAttributes.justification = Justification.CENTER;
    else if (anchor === "end") frame.paragraphs[0].paragraphAttributes.justification = Justification.RIGHT;
    else frame.paragraphs[0].paragraphAttributes.justification = Justification.LEFT;
    frame.opacity = Number(element.opacity === undefined ? 1 : element.opacity) * 100;
    if (Number(element.rotation || 0)) frame.rotate(-Number(element.rotation));
    frame.move(root, ElementPlacement.PLACEATEND);
    frame.zOrder(ZOrderMethod.BRINGTOFRONT);
    return frame;
  }
  function choosePreset() {
    var available = app.tracingPresetsList || app.tracingPresetList;
    if (!available) fail("Illustrator did not expose an Image Trace preset list");
    var requested = config.tracingPreset || "";
    if (requested) {
      for (var exactIndex = 0; exactIndex < available.length; exactIndex += 1) {
        if (String(available[exactIndex]) === requested) return requested;
      }
      fail("Requested Image Trace preset is unavailable: " + requested);
    }
    var candidates = config.tracingPresetCandidates || ["\u9ad8\u4fdd\u771f\u5ea6\u7167\u7247", "[\u9ad8\u8272]", "High Fidelity Photo", "High Color", "High Fidelity Photo (Enhanced)"];
    for (var candidateIndex = 0; candidateIndex < candidates.length; candidateIndex += 1) {
      for (var availableIndex = 0; availableIndex < available.length; availableIndex += 1) {
        if (String(available[availableIndex]).toLowerCase() === String(candidates[candidateIndex]).toLowerCase()) return String(available[availableIndex]);
      }
    }
    for (var fallbackIndex = 0; fallbackIndex < available.length; fallbackIndex += 1) {
      var label = String(available[fallbackIndex]).toLowerCase();
      if ((label.indexOf("high") >= 0 && (label.indexOf("fidelity") >= 0 || label.indexOf("color") >= 0)) || label.indexOf("\u9ad8\u4fdd\u771f") >= 0 || label.indexOf("\u9ad8\u8272") >= 0) return String(available[fallbackIndex]);
    }
    fail("No high-fidelity Image Trace preset is available; presets=" + available.join(", "));
  }
  function saveAi(document, path) {
    var options = new IllustratorSaveOptions();
    options.pdfCompatible = true;
    options.compressed = true;
    document.saveAs(file(path), options);
  }
  function exportPng(document, path) {
    var options = new ExportOptionsPNG24();
    options.antiAliasing = true;
    options.transparency = false;
    options.artBoardClipping = true;
    options.horizontalScale = 100;
    options.verticalScale = 100;
    document.exportFile(file(path), ExportType.PNG24, options);
  }
  function directChildren(group) {
    var children = [];
    for (var index = group.pageItems.length - 1; index >= 0; index -= 1) {
      var item = group.pageItems[index];
      try { if (item.parent === group) children.push(item); } catch (ignoredParent) {}
    }
    return children;
  }
  function boundsArray(item) {
    var bounds = item.geometricBounds;
    return [Number(bounds[0]), Number(bounds[1]), Number(bounds[2]), Number(bounds[3])];
  }
  function appearanceRisk(item) {
    var risk = false;
    try { if (Number(item.opacity) < 99.999) risk = true; } catch (ignoredOpacity) {}
    try { if (String(item.blendingMode) !== String(BlendModes.NORMAL)) risk = true; } catch (ignoredBlend) {}
    try { if (item.clipped) risk = true; } catch (ignoredClip) {}
    return risk;
  }
  function describeRenderNodes(children) {
    var nodes = [];
    for (var index = 0; index < children.length; index += 1) {
      var child = children[index];
      if (!child.name || child.name.indexOf("FESILENT_TEXT_") !== 0) child.name = "FESILENT_NATIVE_ITEM_" + ("000000" + index).slice(-6);
      var childBounds = boundsArray(child);
      var signature = child.name + "|" + child.typename + "|" + childBounds.join(",");
      try { if (child.typename === "TextFrame") signature += "|" + child.contents; } catch (ignoredText) {}
      var textContent = null;
      try { if (child.typename === "TextFrame") textContent = normalizedContent(child.contents); } catch (ignoredTextContent) {}
      nodes.push({
        render_node_id: child.name,
        native_type: child.typename,
        bounds: childBounds,
        checksum: checksum(signature),
        paint_order: index,
        appearance_atomic: true,
        appearance_risk: appearanceRisk(child),
        text_content: textContent
      });
    }
    return nodes;
  }
  function groupNativeTransfers(root, children, batchSize) {
    var transfers = [];
    var size = Math.max(1, Number(batchSize || 20));
    for (var start = 0; start < children.length; start += size) {
      var end = Math.min(children.length, start + size);
      var group = root.groupItems.add();
      group.name = "FESILENT_NATIVE_TRANSFER_" + ("000000" + transfers.length).slice(-6);
      var ids = [];
      for (var index = start; index < end; index += 1) {
        var child = children[index];
        ids.push(child.name);
        child.move(group, ElementPlacement.PLACEATEND);
        child.zOrder(ZOrderMethod.BRINGTOFRONT);
      }
      group.zOrder(ZOrderMethod.BRINGTOFRONT);
      transfers.push({id: group.name, render_node_ids: ids});
    }
    return transfers;
  }
  function checksum(value) {
    var hash = 2166136261;
    var text = String(value);
    for (var index = 0; index < text.length; index += 1) {
      hash ^= text.charCodeAt(index);
      hash += (hash << 1) + (hash << 4) + (hash << 7) + (hash << 8) + (hash << 24);
    }
    return (hash >>> 0).toString(16);
  }
  function buildNativeCache(canvas, manifest) {
    var document = app.documents.add(DocumentColorSpace.RGB, Number(canvas.width), Number(canvas.height));
    document.artboards[0].artboardRect = [0, Number(canvas.height), Number(canvas.width), 0];
    var placed = document.placedItems.add();
    placed.file = file(config.cleanedImage);
    placed.position = [0, Number(canvas.height)];
    placed.width = Number(canvas.width);
    placed.height = Number(canvas.height);
    var plugin = placed.trace();
    var preset = choosePreset();
    if (!plugin.tracing.tracingOptions.loadFromPreset(preset)) fail("Could not load Image Trace preset: " + preset);
    app.redraw();
    var expanded = plugin.tracing.expandTracing();
    if (!expanded) fail("Image Trace expand returned no native artwork");
    expanded.name = config.cacheRootName;
    var elements = manifest.text_elements || [];
    if (document.textFrames.length !== 0) fail("Image Trace unexpectedly produced live text; normal text must come only from the manifest");
    var expectedTextIds = {};
    for (var textIndex = 0; textIndex < elements.length; textIndex += 1) {
      var textId = String(elements[textIndex].id || "");
      if (!textId || expectedTextIds[textId]) fail("Text manifest contains a duplicate or empty id: " + textId);
      expectedTextIds[textId] = normalizedContent(elements[textIndex].content || "");
      createTextFrame(document, expanded, elements[textIndex], Number(canvas.width), Number(canvas.height));
    }
    if (document.textFrames.length !== elements.length) fail("Live text count mismatch after manifest insertion");
    var verifiedTextIds = [];
    for (var expectedTextId in expectedTextIds) if (expectedTextIds.hasOwnProperty(expectedTextId)) {
      var expectedTextName = "FESILENT_TEXT_" + expectedTextId;
      var matchingFrame = findNamed(document.textFrames, expectedTextName);
      if (!matchingFrame) fail("Manifest text was not created exactly once: " + expectedTextId);
      if (normalizedContent(matchingFrame.contents) !== expectedTextIds[expectedTextId]) fail("Live text content differs from manifest: " + expectedTextId);
      verifiedTextIds.push(expectedTextId);
    }
    if (document.rasterItems.length || document.placedItems.length || document.pluginItems.length) {
      fail("Native cache still contains raster, placed, or live tracing objects after Expand");
    }
    var children = directChildren(expanded);
    var originalItemCount = children.length;
    var renderNodes = describeRenderNodes(children);
    var transferBatches = groupNativeTransfers(expanded, children, config.batchSize);
    var nativeIndex = {
      schema_version: "2.0",
      mode: "reference-fidelity",
      cache_type: "native-ai",
      cache_root_name: config.cacheRootName,
      canvas: canvas,
      tracing_preset: preset,
      render_nodes: renderNodes,
      transfer_batches: transferBatches,
      render_node_count: renderNodes.length,
      object_count: renderNodes.length,
      native_item_count: originalItemCount,
      live_text_contract: {
        status: "PASS",
        expected_count: elements.length,
        created_count: document.textFrames.length,
        text_ids: verifiedTextIds,
        normal_text_source: "manifest-only",
        trace_input: config.cleanedImage
      },
      raster_items: document.rasterItems.length,
      placed_items: document.placedItems.length,
      plugin_items: document.pluginItems.length
    };
    writeText(config.nativeIndex, jsonStringify(nativeIndex));
    saveAi(document, config.nativeCacheAi);
    exportPng(document, config.qaPng);
    return {document: document, root: expanded, index: nativeIndex, children: directChildren(expanded)};
  }
  function openNativeCache(canvas) {
    var document = app.open(file(config.nativeCacheAi));
    var root = findNamed(document.groupItems, config.cacheRootName);
    if (!root) fail("Native cache root is missing: " + config.cacheRootName);
    var nativeIndex = parseJson(config.nativeIndex);
    return {document: document, root: root, index: nativeIndex, children: directChildren(root)};
  }
  function ensureTargetGroup(document, layer, name) {
    var existing = findNamed(layer.groupItems, name);
    if (existing) return existing;
    var created = layer.groupItems.add();
    created.name = name;
    return created;
  }
  function drawAttribution(targetDocument, layer, targetRoot) {
    var group = findNamed(targetRoot.groupItems, config.attributionGroupName);
    if (!group) group = findNamed(targetDocument.groupItems, config.attributionGroupName);
    if (!group) {
      group = targetRoot.groupItems.add();
      group.name = config.attributionGroupName;
    }
    var existing = findNamed(group.textFrames, config.attributionObjectName);
    if (existing) {
      group.zOrder(ZOrderMethod.BRINGTOFRONT);
      app.redraw();
      return;
    }
    var artboard = targetDocument.artboards[targetDocument.artboards.getActiveArtboardIndex()].artboardRect;
    var width = artboard[2] - artboard[0];
    var height = artboard[1] - artboard[3];
    var margin = Math.min(18, Math.max(8, Math.min(width, height) * 0.025));
    var size = Math.min(12, Math.max(9, Math.min(width, height) * 0.018));
    var frame = layer.textFrames.pointText([artboard[2] - margin, artboard[3] + margin + size]);
    frame.contents = config.attributionText;
    frame.name = config.attributionObjectName;
    frame.textRange.characterAttributes.size = size;
    frame.textRange.characterAttributes.fillColor = rgb(config.attributionColor);
    frame.paragraphs[0].paragraphAttributes.justification = Justification.RIGHT;
    frame.move(group, ElementPlacement.PLACEATEND);
    frame.zOrder(ZOrderMethod.BRINGTOFRONT);
    group.zOrder(ZOrderMethod.BRINGTOFRONT);
    app.redraw();
  }
  function placement(canvas, targetDocument) {
    var artboard = targetDocument.artboards[targetDocument.artboards.getActiveArtboardIndex()].artboardRect;
    var width = artboard[2] - artboard[0];
    var height = artboard[1] - artboard[3];
    var scale = Math.min((width * Number(config.maxWidthFraction)) / Number(canvas.width), (height * Number(config.maxHeightFraction)) / Number(canvas.height));
    if (config.preserveOneToOne && width >= Number(canvas.width) && height >= Number(canvas.height)) scale = 1;
    var destinationWidth = Number(canvas.width) * scale;
    var destinationHeight = Number(canvas.height) * scale;
    return {scale: scale, left: artboard[0] + (width - destinationWidth) / 2, top: artboard[1] - (height - destinationHeight) / 2, sourceTop: Number(canvas.height)};
  }
  function duplicateMapped(source, destinationGroup, map) {
    var sourceBounds = boundsArray(source);
    var duplicate;
    try {
      duplicate = source.duplicate(destinationGroup, ElementPlacement.PLACEATEND);
    } catch (crossDocumentGroupError) {
      duplicate = source.duplicate(destinationGroup.layer, ElementPlacement.PLACEATEND);
      duplicate.move(destinationGroup, ElementPlacement.PLACEATEND);
    }
    var percent = map.scale * 100;
    duplicate.resize(percent, percent, true, true, true, true, percent, Transformation.TOPLEFT);
    duplicate.position = [map.left + sourceBounds[0] * map.scale, map.top - (map.sourceTop - sourceBounds[1]) * map.scale];
    duplicate.zOrder(ZOrderMethod.BRINGTOFRONT);
    return duplicate;
  }
  function setSemanticMetadata(item, semanticId, renderNodeId, fragmentId) {
    var payload = {semantic_object_id: semanticId || "uncertain", render_node_id: renderNodeId || null, fragment_id: fragmentId || null};
    try { item.note = jsonStringify(payload); } catch (ignoredNote) {}
    try {
      var tag = item.tags.add();
      tag.name = "fesilent.semantic_object_id";
      tag.value = String(payload.semantic_object_id);
    } catch (ignoredTag) {}
  }
  function sceneMaps(scene) {
    var membershipByNode = {};
    var fragmentByNode = {};
    var fragmentById = {};
    var objectById = {};
    var memberships = scene.memberships || [];
    var fragments = scene.fragments || [];
    var objects = scene.objects || [];
    for (var objectIndex = 0; objectIndex < objects.length; objectIndex += 1) objectById[objects[objectIndex].id] = objects[objectIndex];
    for (var memberIndex = 0; memberIndex < memberships.length; memberIndex += 1) membershipByNode[memberships[memberIndex].render_node_id] = memberships[memberIndex];
    for (var fragmentIndex = 0; fragmentIndex < fragments.length; fragmentIndex += 1) {
      var fragment = fragments[fragmentIndex];
      fragmentById[fragment.id] = fragment;
      var ids = fragment.render_node_ids || [];
      for (var idIndex = 0; idIndex < ids.length; idIndex += 1) fragmentByNode[ids[idIndex]] = fragment.id;
    }
    return {membershipByNode: membershipByNode, fragmentByNode: fragmentByNode, fragmentById: fragmentById, objectById: objectById};
  }
  function semanticNodeName(maps, semanticId, renderNodeId) {
    var semantic = maps.objectById[semanticId];
    var prefix = semantic && semantic.name ? semantic.name : semanticId;
    return String(prefix || "Uncertain") + "__" + String(renderNodeId || "node");
  }
  function organizeContainer(container, destination, scene) {
    var maps = sceneMaps(scene);
    var children = directChildren(container);
    var currentFragment = null;
    var currentGroup = null;
    var organized = 0;
    for (var index = 0; index < children.length; index += 1) {
      var child = children[index];
      var nodeId = child.name;
      var membership = maps.membershipByNode[nodeId];
      if (!membership) fail("Semantic membership is missing for render node: " + nodeId);
      var fragmentId = maps.fragmentByNode[nodeId];
      var fragment = maps.fragmentById[fragmentId];
      if (!fragment) fail("Semantic fragment is missing for render node: " + nodeId);
      var physical = Boolean(fragment.physical_group_candidate) && Number(fragment.physical_group_safety || 0) > 0;
      if (physical) {
        if (currentFragment !== fragmentId) {
          currentGroup = destination.groupItems.add();
          currentGroup.name = fragment.name;
          setSemanticMetadata(currentGroup, fragment.semantic_object_id, null, fragment.id);
          currentGroup.zOrder(ZOrderMethod.BRINGTOFRONT);
          currentFragment = fragmentId;
        }
        setSemanticMetadata(child, membership.semantic_object_id, nodeId, fragmentId);
        child.move(currentGroup, ElementPlacement.PLACEATEND);
        child.zOrder(ZOrderMethod.BRINGTOFRONT);
      } else {
        currentFragment = null;
        currentGroup = null;
        child.name = semanticNodeName(maps, membership.semantic_object_id, nodeId);
        setSemanticMetadata(child, membership.semantic_object_id, nodeId, fragmentId);
        if (child.parent !== destination) child.move(destination, ElementPlacement.PLACEATEND);
        child.zOrder(ZOrderMethod.BRINGTOFRONT);
      }
      organized += 1;
    }
    if (container !== destination) {
      try { container.remove(); } catch (ignoredRemove) {}
    }
    return organized;
  }
  function organizeSourceForQa(source, scene) {
    var transfers = source.index.transfer_batches || [];
    for (var transferIndex = 0; transferIndex < transfers.length; transferIndex += 1) {
      var transfer = findNamed(source.root.groupItems, transfers[transferIndex].id);
      if (!transfer) fail("Native transfer group is missing: " + transfers[transferIndex].id);
      var transferChildren = directChildren(transfer);
      for (var childIndex = 0; childIndex < transferChildren.length; childIndex += 1) {
        transferChildren[childIndex].move(source.root, ElementPlacement.PLACEATEND);
        transferChildren[childIndex].zOrder(ZOrderMethod.BRINGTOFRONT);
      }
      transfer.remove();
    }
    return organizeContainer(source.root, source.root, scene);
  }
  function semanticId(item) {
    try {
      if (!item.note) return "";
      var metadata = jsonParse(item.note);
      return metadata && metadata.semantic_object_id ? String(metadata.semantic_object_id) : "";
    } catch (ignoredMetadata) { return ""; }
  }
  function hideSemanticObject(container, requestedId) {
    var children = directChildren(container);
    var hidden = 0;
    for (var index = 0; index < children.length; index += 1) {
      var child = children[index];
      if (semanticId(child) === requestedId) {
        child.hidden = true;
        hidden += 1;
      } else if (child.typename === "GroupItem") {
        hidden += hideSemanticObject(child, requestedId);
      }
    }
    return hidden;
  }
  function playback(source, targetDocument, canvas, scene, plan) {
    targetDocument.activate();
    var layer = targetDocument.activeLayer;
    var root = ensureTargetGroup(targetDocument, layer, config.targetRootName);
    var content = findNamed(root.groupItems, config.contentGroupName);
    if (!content) {
      content = root.groupItems.add();
      content.name = config.contentGroupName;
    }
    drawAttribution(targetDocument, layer, root);
    var map = placement(canvas, targetDocument);
    var playbackState = {schema_version: "2.0", mode: "reference-fidelity", total_render_nodes: source.index.render_nodes.length, total_batches: plan.batches.length, completed_batches: [], batches: [], errors: []};
    if (file(config.playback).exists) {
      try { playbackState = parseJson(config.playback); } catch (ignoredPlayback) {}
    }
    var completed = {};
    var completedList = playbackState.completed_batches || [];
    for (var completedIndex = 0; completedIndex < completedList.length; completedIndex += 1) completed[completedList[completedIndex]] = true;
    var sourceTransfers = {};
    var sourceChildren = directChildren(source.root);
    for (var sourceIndex = 0; sourceIndex < sourceChildren.length; sourceIndex += 1) sourceTransfers[sourceChildren[sourceIndex].name] = sourceChildren[sourceIndex];
    var indexedTransfers = source.index.transfer_batches || [];
    if (indexedTransfers.length !== plan.batches.length) fail("Native transfer batches do not match playback plan");
    for (var batchIndex = 0; batchIndex < plan.batches.length; batchIndex += 1) {
      var batch = plan.batches[batchIndex];
      if (completed[batch.id]) continue;
      var ids = batch.render_node_ids || [];
      var indexedTransfer = indexedTransfers[batchIndex];
      if (indexedTransfer.render_node_ids.join("|") !== ids.join("|")) fail("Playback batch render-node order differs from native cache");
      var transfer = sourceTransfers[indexedTransfer.id];
      if (!transfer) fail("Native cache transfer group is missing: " + indexedTransfer.id);
      var duplicate = duplicateMapped(transfer, content, map);
      duplicate.name = "FESILENT_TRANSFER_TARGET_" + batch.id;
      var organizedCount = organizeContainer(duplicate, content, scene);
      if (organizedCount !== ids.length) fail("Semantic transfer count mismatch for " + batch.id);
      completed[batch.id] = true;
      playbackState.completed_batches.push(batch.id);
      playbackState.batches.push({id: batch.id, render_node_ids: ids, completed: true});
      writeText(config.playback, jsonStringify(playbackState));
      root.zOrder(ZOrderMethod.BRINGTOFRONT);
      var attributionGroup = findNamed(root.groupItems, config.attributionGroupName);
      if (attributionGroup) attributionGroup.zOrder(ZOrderMethod.BRINGTOFRONT);
      app.redraw();
      if (Number(config.delayMs || 0) > 0) $.sleep(Number(config.delayMs));
    }
    return {root: root, map: map, playback: playbackState};
  }

  var sourceDocument = null;
  try {
    var canvas = parseJson(config.canonicalCanvas);
    var operation = String(config.operation || "playback");
    if (operation === "build-cache") {
      var manifest = parseJson(config.textManifest);
      var built = buildNativeCache(canvas, manifest);
      sourceDocument = built.document;
      sourceDocument.close(SaveOptions.DONOTSAVECHANGES);
      sourceDocument = null;
      return "OK|operation=build-cache|render_nodes=" + built.index.render_node_count;
    }
    if (operation === "semantic-qa") {
      var qaSource = openNativeCache(canvas);
      sourceDocument = qaSource.document;
      var qaScene = parseJson(config.semanticScene);
      var organized = organizeSourceForQa(qaSource, qaScene);
      exportPng(sourceDocument, config.semanticQaPng);
      sourceDocument.close(SaveOptions.DONOTSAVECHANGES);
      sourceDocument = null;
      return "OK|operation=semantic-qa|organized=" + organized;
    }
    if (operation === "semantic-edit-qa") {
      var editSource = openNativeCache(canvas);
      sourceDocument = editSource.document;
      var editScene = parseJson(config.semanticScene);
      organizeSourceForQa(editSource, editScene);
      var requestedSemanticId = String(config.semanticEditObjectId || "");
      if (!requestedSemanticId) fail("semanticEditObjectId is required");
      var hiddenCount = hideSemanticObject(editSource.root, requestedSemanticId);
      if (hiddenCount < 1) fail("No native object matched semanticEditObjectId: " + requestedSemanticId);
      exportPng(sourceDocument, config.semanticEditQaPng);
      sourceDocument.close(SaveOptions.DONOTSAVECHANGES);
      sourceDocument = null;
      return "OK|operation=semantic-edit-qa|semantic_object_id=" + requestedSemanticId + "|hidden=" + hiddenCount;
    }
    if (operation !== "playback") fail("Unknown reference-fidelity operation: " + operation);
    if (app.documents.length < 1) fail("An open Illustrator target document is required");
    var targetDocument = findDocument(config.targetDocumentName);
    if (!targetDocument) fail("Target document is no longer open: " + config.targetDocumentName);
    var source = openNativeCache(canvas);
    sourceDocument = source.document;
    var scene = parseJson(config.semanticScene);
    var plan = parseJson(config.playbackPlan);
    var played = playback(source, targetDocument, canvas, scene, plan);
    saveAi(targetDocument, config.outputAi);
    if (config.targetPreview) exportPng(targetDocument, config.targetPreview);
    sourceDocument.close(SaveOptions.DONOTSAVECHANGES);
    sourceDocument = null;
    var result = {
      ok: true,
      mode: "reference-fidelity",
      native_cache_ai: config.nativeCacheAi,
      native_index: config.nativeIndex,
      semantic_scene: config.semanticScene,
      playback_plan: config.playbackPlan,
      playback: config.playback,
      ai: config.outputAi,
      qa_png: config.qaPng,
      semantic_qa_png: config.semanticQaPng,
      target_preview: config.targetPreview,
      render_node_count: source.index.render_node_count,
      completed_batch_count: played.playback.completed_batches.length,
      scale_to_target: played.map.scale,
      placement: played.map,
      target_root_name: config.targetRootName,
      target_content_group_name: config.contentGroupName,
      target_attribution_group_name: config.attributionGroupName,
      target_document_name: targetDocument.name,
      target_document_color_space: String(targetDocument.documentColorSpace)
    };
    writeText(config.resultJson, jsonStringify(result));
    return "OK|result=" + config.resultJson;
  } catch (error) {
    try { if (sourceDocument) sourceDocument.close(SaveOptions.DONOTSAVECHANGES); } catch (ignoredClose) {}
    return "ERROR|" + error.message + "|line=" + error.line;
  }
})();
