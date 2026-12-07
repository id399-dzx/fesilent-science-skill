(function () {
  if (typeof FESILENT_NATIVE_ILLUSTRATOR_CONFIG === "undefined") {
    return "ERROR|Missing FESILENT_NATIVE_ILLUSTRATOR_CONFIG";
  }
  var config = FESILENT_NATIVE_ILLUSTRATOR_CONFIG;

  function fail(message) { throw new Error(message); }
  function strictJsonParse(source) {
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
          else if (escape === "u") {
            hex = text.substr(index, 4);
            if (!/^[0-9a-fA-F]{4}$/.test(hex)) error("invalid unicode escape");
            result += String.fromCharCode(parseInt(hex, 16)); index += 4;
          } else error("invalid escape");
        } else {
          if (character.charCodeAt(0) < 32) error("control character in string");
          result += character;
        }
      }
      error("unterminated string");
    }
    function value() {
      space();
      var character = text.charAt(index), result, key, numberText, start;
      if (character === '"') return stringValue();
      if (character === "{") {
        result = {}; index += 1; space();
        if (text.charAt(index) === "}") { index += 1; return result; }
        while (true) {
          space(); key = stringValue(); space();
          if (text.charAt(index++) !== ":") error("expected colon");
          result[key] = value(); space(); character = text.charAt(index++);
          if (character === "}") return result;
          if (character !== ",") error("expected comma or object end");
        }
      }
      if (character === "[") {
        result = []; index += 1; space();
        if (text.charAt(index) === "]") { index += 1; return result; }
        while (true) {
          result.push(value()); space(); character = text.charAt(index++);
          if (character === "]") return result;
          if (character !== ",") error("expected comma or array end");
        }
      }
      if (text.substr(index, 4) === "true") { index += 4; return true; }
      if (text.substr(index, 5) === "false") { index += 5; return false; }
      if (text.substr(index, 4) === "null") { index += 4; return null; }
      start = index;
      if (text.charAt(index) === "-") index += 1;
      if (text.charAt(index) === "0") index += 1;
      else { if (!/[1-9]/.test(text.charAt(index))) error("expected value"); while (/[0-9]/.test(text.charAt(index))) index += 1; }
      if (text.charAt(index) === ".") { index += 1; if (!/[0-9]/.test(text.charAt(index))) error("invalid number"); while (/[0-9]/.test(text.charAt(index))) index += 1; }
      if (/e/i.test(text.charAt(index))) { index += 1; if (/[+-]/.test(text.charAt(index))) index += 1; if (!/[0-9]/.test(text.charAt(index))) error("invalid exponent"); while (/[0-9]/.test(text.charAt(index))) index += 1; }
      numberText = text.substring(start, index); result = Number(numberText);
      if (!isFinite(result)) error("invalid number");
      return result;
    }
    var parsed = value(); space();
    if (index !== text.length) error("trailing content");
    return parsed;
  }
  function readText(path) {
    var file = new File(path);
    if (!file.exists) fail("File does not exist: " + path);
    file.encoding = "UTF-8";
    if (!file.open("r")) fail("Could not open file: " + path);
    var content = file.read(); file.close();
    if (content.length && content.charCodeAt(0) === 65279) content = content.substring(1);
    return content;
  }
  function readJson(path) { return strictJsonParse(readText(path)); }
  function jsonQuote(value) {
    return '"' + String(value).replace(/\\/g, "\\\\").replace(/"/g, '\\"').replace(/\r/g, "\\r").replace(/\n/g, "\\n").replace(/\t/g, "\\t") + '"';
  }
  function jsonStringify(value) {
    if (value === null || value === undefined) return "null";
    if (typeof value === "string") return jsonQuote(value);
    if (typeof value === "number") return isFinite(value) ? String(value) : "null";
    if (typeof value === "boolean") return value ? "true" : "false";
    if (value instanceof Array) {
      var entries = [];
      for (var index = 0; index < value.length; index += 1) entries.push(jsonStringify(value[index]));
      return "[" + entries.join(",") + "]";
    }
    var properties = [];
    for (var key in value) if (value.hasOwnProperty(key)) properties.push(jsonQuote(key) + ":" + jsonStringify(value[key]));
    return "{" + properties.join(",") + "}";
  }
  function writeText(path, value) {
    var file = new File(path); file.encoding = "UTF-8";
    if (!file.open("w")) fail("Could not write file: " + path);
    file.write(value); file.close();
  }
  function rgb(hex) {
    var value = String(hex || "#000000").replace("#", "");
    if (!/^[0-9a-fA-F]{6}$/.test(value)) fail("Unsupported RGB color: " + hex);
    var color = new RGBColor();
    color.red = parseInt(value.substring(0, 2), 16);
    color.green = parseInt(value.substring(2, 4), 16);
    color.blue = parseInt(value.substring(4, 6), 16);
    return color;
  }
  function safeName(value) { return String(value).replace(/[^A-Za-z0-9_.:-]/g, "_"); }
  function objectName(id) { return "FESILENT_NATIVE__" + safeName(id); }
  function transientName(id) { return "FESILENT_DRAFT__" + safeName(id); }
  function textName(id) { return "FESILENT_TEXT_" + safeName(id); }
  function findDocument(name) {
    for (var index = 0; index < app.documents.length; index += 1) if (app.documents[index].name === name) return app.documents[index];
    fail("Target Illustrator document is no longer open: " + name);
  }
  function findNamedGroup(container, name) {
    for (var index = 0; index < container.groupItems.length; index += 1) {
      try { if (container.groupItems[index].name === name) return container.groupItems[index]; } catch (ignored) {}
    }
    return null;
  }
  function findNamedPageItem(container, name) {
    for (var index = 0; index < container.pageItems.length; index += 1) {
      try { if (container.pageItems[index].name === name) return container.pageItems[index]; } catch (ignored) {}
    }
    for (var gi = 0; gi < container.groupItems.length; gi += 1) {
      var nested = findNamedPageItem(container.groupItems[gi], name);
      if (nested !== null) return nested;
    }
    return null;
  }
  function collectPageItems(container, output) {
    for (var ci = 0; ci < container.pageItems.length; ci += 1) {
      var child = container.pageItems[ci];
      if (child.parent.name !== container.name) continue;
      output.push(child);
      if (child.typename === 'GroupItem') collectPageItems(child, output);
    }
    return output;
  }
  function ensureRoot(document) {
    var layer = document.activeLayer;
    var root = findNamedGroup(layer, config.rootName);
    if (root === null) { root = layer.groupItems.add(); root.name = config.rootName; }
    return root;
  }
  function mapPoint(x, y, transform) {
    return [Number(transform.origin_left) + Number(x) * Number(transform.scale), Number(transform.origin_top) - Number(y) * Number(transform.scale)];
  }
  function blendMode(value) {
    var name = String(value || "normal").toLowerCase();
    if (name === "multiply") return BlendModes.MULTIPLY;
    if (name === "screen") return BlendModes.SCREEN;
    if (name === "overlay") return BlendModes.OVERLAY;
    if (name === "soft-light" || name === "softlight") return BlendModes.SOFTLIGHT;
    return BlendModes.NORMAL;
  }
  function capMode(value) {
    var name = String(value || "round").toLowerCase();
    if (name === "butt") return StrokeCap.BUTTENDCAP;
    if (name === "square") return StrokeCap.PROJECTINGENDCAP;
    return StrokeCap.ROUNDENDCAP;
  }
  function joinMode(value) {
    var name = String(value || "round").toLowerCase();
    if (name === "miter") return StrokeJoin.MITERENDJOIN;
    if (name === "bevel") return StrokeJoin.BEVELENDJOIN;
    return StrokeJoin.ROUNDENDJOIN;
  }
  function configureGradient(document, item, fill, objectId) {
    // Long swatch names fail on validated Illustrator 30.x ("name not found").
    // Keep full identity in object notes; use a bounded job/object index here.
    var gradientName = "FES_G_" + String(scene.scene_hash).substring(0, 8) + "_";
    var sourceIndex = -1;
    for (var si = 0; si < scene.objects.length; si += 1) {
      if (objectId.substring(0, objectId.lastIndexOf('_')) === scene.objects[si].id) { sourceIndex = si; break; }
    }
    if (sourceIndex < 0) fail('Gradient object identity missing');
    gradientName += sourceIndex + '_' + objectId.substring(objectId.lastIndexOf('_') + 1);
    var gradient = null;
    // Some Illustrator builds return a lazy invalid proxy for getByName rather
    // than throwing immediately; indexed enumeration avoids that stale handle.
    for (var gi = 0; gi < document.gradients.length; gi += 1) {
      if (document.gradients[gi].name === gradientName) { gradient = document.gradients[gi]; break; }
    }
    if (gradient === null) { gradient = document.gradients.add(); gradient.name = gradientName; }
    gradient.type = fill.type === "radial-gradient" ? GradientType.RADIAL : GradientType.LINEAR;
    while (gradient.gradientStops.length < fill.stops.length) gradient.gradientStops.add();
    for (var index = 0; index < gradient.gradientStops.length; index += 1) {
      var stop = gradient.gradientStops[index];
      var source = fill.stops[Math.min(index, fill.stops.length - 1)];
      stop.rampPoint = Number(source.offset) * 100;
      stop.color = rgb(source.color);
      try { stop.opacity = Number(source.opacity) * 100; } catch (ignoredOpacity) {}
    }
    var gradientColor = new GradientColor(); gradientColor.gradient = gradient;
    var gb = item.geometricBounds, gw = gb[2]-gb[0], gh = gb[1]-gb[3];
    var radians = Number(fill.angle || 0) * Math.PI / 180;
    var span = Math.abs(gw * Math.cos(radians)) + Math.abs(gh * Math.sin(radians));
    gradientColor.origin = fill.type === 'radial-gradient' ? [(gb[0]+gb[2])/2,(gb[1]+gb[3])/2] : [(gb[0]+gb[2]-span)/2,(gb[1]+gb[3])/2];
    gradientColor.length = Math.max(.01, fill.type === 'radial-gradient' ? Math.max(gw,gh)/2 : span);
    item.fillColor = gradientColor;
    // GradientColor.angle is ignored by some Illustrator releases. Transform
    // only the fill gradient, never anchors or structural lines.
    if (fill.type === 'linear-gradient' && Number(fill.angle || 0)) item.rotate(Number(fill.angle), false, false, true, false, Transformation.CENTER);
    if (fill.type === 'linear-gradient' && fill.start && fill.end) {
      // Keep the rotated fill matrix; bind its origin/length to the reviewed
      // source sampling axis rather than the object's changing bounding box.
      gradientColor = item.fillColor;
      gradientColor.origin = mapPoint(fill.start[0], fill.start[1], config.transform);
      var axisDx = Number(fill.end[0])-Number(fill.start[0]), axisDy = Number(fill.end[1])-Number(fill.start[1]);
      gradientColor.length = Math.sqrt(axisDx*axisDx+axisDy*axisDy)*Number(config.transform.scale);
      item.fillColor = gradientColor;
    }
  }
  function appearanceTargets(item) {
    var targets = [], index;
    if (item.typename === "CompoundPathItem") {
      for (index = 0; index < item.pathItems.length; index += 1) targets.push(item.pathItems[index]);
    } else targets.push(item);
    return targets;
  }
  function applyStyle(document, item, style, objectId) {
    var fill = style.fill || {type: "none"}, stroke = style.stroke || {type: "none"}, targets = appearanceTargets(item), target, targetIndex;
    for (targetIndex = 0; targetIndex < targets.length; targetIndex += 1) {
      target = targets[targetIndex];
      if (fill.type === "none") target.filled = false;
      else {
        target.filled = true;
        if (fill.type === "solid") target.fillColor = rgb(fill.color);
        else configureGradient(document, target, fill, objectId + "_" + targetIndex);
      }
      if (stroke.type === "none") target.stroked = false;
      else {
        target.stroked = true; target.strokeColor = rgb(stroke.color);
        target.strokeWidth = Number(stroke.width) * Number(config.transform.scale);
        try { target.strokeCap = capMode(stroke.cap); } catch (ignoredCap) {}
        try { target.strokeJoin = joinMode(stroke.join); } catch (ignoredJoin) {}
      }
    }
    var opacity = Number(style.opacity === undefined ? 1 : style.opacity);
    if (fill.type !== "none") opacity *= Number(fill.opacity === undefined ? 1 : fill.opacity);
    else if (stroke.type !== "none") opacity *= Number(stroke.opacity === undefined ? 1 : stroke.opacity);
    item.opacity = Math.max(0, Math.min(100, opacity * 100));
    try { item.blendingMode = blendMode(style.blend_mode); } catch (ignoredBlend) {}
  }
  function draftStyle(document, item, style, objectId) {
    var targets = appearanceTargets(item), index;
    for (index = 0; index < targets.length; index += 1) {
      targets[index].filled = false; targets[index].stroked = true;
      targets[index].strokeColor = rgb(style.stroke.color); targets[index].strokeWidth = Number(style.stroke.width) * Number(config.transform.scale);
      try { targets[index].strokeCap = StrokeCap.ROUNDENDCAP; targets[index].strokeJoin = StrokeJoin.ROUNDENDJOIN; } catch (ignoredLineStyle) {}
    }
    item.opacity = Number(style.stroke.opacity === undefined ? 1 : style.stroke.opacity) * 100;
  }
  function commandPoints(commands) {
    var points = [];
    for (var index = 0; index < commands.length; index += 1) {
      var command = commands[index], cmd = command.cmd;
      if (cmd === "Z") continue;
      var point = {anchor: [Number(command.x), Number(command.y)], left: null, right: null};
      point.left = [point.anchor[0], point.anchor[1]]; point.right = [point.anchor[0], point.anchor[1]];
      if (cmd === "C") {
        if (!points.length) fail("A cubic command cannot begin a path");
        points[points.length - 1].right = [Number(command.c1x), Number(command.c1y)];
        point.left = [Number(command.c2x), Number(command.c2y)];
      }
      points.push(point);
    }
    // SVG explicitly returns to M before Z. Illustrator merges coincident end
    // anchors in setEntirePath; merge ourselves and retain the incoming handle.
    if (commands.length && commands[commands.length - 1].cmd === "Z" && points.length > 1) {
      var last = points[points.length - 1], first = points[0];
      if (last.anchor[0] === first.anchor[0] && last.anchor[1] === first.anchor[1]) {
        first.left = last.left; points.pop();
      }
    }
    return points;
  }
  function populatePath(pathItem, commands, closed) {
    var points = commandPoints(commands), anchors = [], index;
    for (index = 0; index < points.length; index += 1) anchors.push(mapPoint(points[index].anchor[0], points[index].anchor[1], config.transform));
    pathItem.setEntirePath(anchors); pathItem.closed = !!closed;
    for (index = 0; index < points.length; index += 1) {
      var destination = pathItem.pathPoints[index];
      destination.anchor = mapPoint(points[index].anchor[0], points[index].anchor[1], config.transform);
      destination.leftDirection = mapPoint(points[index].left[0], points[index].left[1], config.transform);
      destination.rightDirection = mapPoint(points[index].right[0], points[index].right[1], config.transform);
      destination.pointType = (points[index].left[0] !== points[index].anchor[0] || points[index].right[0] !== points[index].anchor[0] || points[index].left[1] !== points[index].anchor[1] || points[index].right[1] !== points[index].anchor[1]) ? PointType.SMOOTH : PointType.CORNER;
    }
  }
  function attachMetadata(item, source) {
    var payload = {job_id: config.jobId, object_id: source.id, semantic_id: source.semantic_id, role: source.role || "draft", paint_order: source.paint_order};
    try { item.note = jsonStringify(payload); } catch (ignoredNote) {}
  }
  function createPathObject(document, parent, source, hidden, isTransient) {
    var name = isTransient ? transientName(source.id) : objectName(source.id);
    var existing = findNamedPageItem(parent, name);
    if (existing !== null) return existing;
    var item, pathIndex;
    if (source.paths.length === 1 && source.kind !== "compound-path") {
      item = parent.pathItems.add(); populatePath(item, source.paths[0], source.closed);
    } else {
      item = parent.compoundPathItems.add();
      for (pathIndex = 0; pathIndex < source.paths.length; pathIndex += 1) {
        var child = item.pathItems.add(); populatePath(child, source.paths[pathIndex], true);
      }
      try { item.pathItems[0].evenodd = true; } catch (ignoredEvenOdd) {}
    }
    item.name = name; item.hidden = !!hidden; attachMetadata(item, source);
    applyStyle(document, item, source.style, source.id);
    return item;
  }
  function objectMap(scene) {
    var result = {};
    for (var index = 0; index < scene.objects.length; index += 1) result[scene.objects[index].id] = scene.objects[index];
    return result;
  }
  function transientMap(plan) {
    var result = {};
    for (var index = 0; index < plan.transient_objects.length; index += 1) result[plan.transient_objects[index].id] = plan.transient_objects[index];
    return result;
  }
  function findAction(plan, actionId) {
    for (var index = 0; index < plan.actions.length; index += 1) if (plan.actions[index].id === actionId) return plan.actions[index];
    fail("Playback action is missing: " + actionId);
  }
  function ensureAttribution(document, root) {
    var groupName = "FESILENT_ATTRIBUTION_" + safeName(config.jobId), group = findNamedGroup(root, groupName);
    if (group !== null) return group;
    group = root.groupItems.add(); group.name = groupName;
    var frame = document.textFrames.pointText([Number(config.attribution.left), Number(config.attribution.top)]);
    frame.name = "FESILENT_ATTRIBUTION_TEXT_" + safeName(config.jobId); frame.contents = "小红书：费思量";
    frame.textRange.characterAttributes.size = 9; frame.textRange.characterAttributes.fillColor = rgb("#333333");
    frame.move(group, ElementPlacement.PLACEATEND);
    group.zOrder(ZOrderMethod.BRINGTOFRONT); return group;
  }
  function applyAction(document, root, scene, plan, action) {
    var objects = objectMap(scene), transients = transientMap(plan), index, id, item;
    if (action.action === "create-transient") {
      for (index = 0; index < action.object_ids.length; index += 1) { id = action.object_ids[index]; createPathObject(document, root, transients[id], false, true); }
    } else if (action.action === "materialize-hidden") {
      for (index = 0; index < action.object_ids.length; index += 1) { id = action.object_ids[index]; createPathObject(document, root, objects[id], true, false); }
    } else if (action.action === "establish-paint-order") {
      for (index = 0; index < action.object_ids.length; index += 1) {
        item = findNamedPageItem(root, objectName(action.object_ids[index])); if (item === null) fail("Missing final path for z-order"); item.zOrder(ZOrderMethod.BRINGTOFRONT);
      }
      var attribution = findNamedGroup(root, "FESILENT_ATTRIBUTION_" + safeName(config.jobId)); if (attribution !== null) attribution.zOrder(ZOrderMethod.BRINGTOFRONT);
    } else if (action.action === "reveal-contours") {
      for (index = 0; index < action.object_ids.length; index += 1) {
        id = action.object_ids[index]; item = findNamedPageItem(root, objectName(id)); if (item === null) fail("Missing contour path: " + id);
        item.hidden = false; draftStyle(document, item, action.draft_style, id);
      }
    } else if (action.action === "apply-final-style") {
      for (index = 0; index < action.object_ids.length; index += 1) {
        id = action.object_ids[index]; item = findNamedPageItem(root, objectName(id)); if (item === null) fail("Missing final path: " + id);
        item.hidden = false; applyStyle(document, item, objects[id].style, id);
      }
    } else if (action.action === "remove-transient") {
      for (index = 0; index < action.object_ids.length; index += 1) { item = findNamedPageItem(root, transientName(action.object_ids[index])); if (item !== null) item.remove(); }
    } else if (action.action === "group-safe-contiguous") {
      var groupName = "FESILENT_SEMANTIC__" + safeName(action.semantic_id), semanticGroup = findNamedGroup(root, groupName);
      if (semanticGroup === null) {
        semanticGroup = root.groupItems.add(); semanticGroup.name = groupName;
        for (index = 0; index < action.object_ids.length; index += 1) {
          item = findNamedPageItem(root, objectName(action.object_ids[index])); if (item === null) fail("Missing semantic member: " + action.object_ids[index]);
          // Members arrive back-to-front. PLACEATEND reverses their painting.
          item.move(semanticGroup, ElementPlacement.PLACEATBEGINNING);
        }
        try { semanticGroup.note = jsonStringify({job_id: config.jobId, semantic_id: action.semantic_id, physical_group_safety: true}); } catch (ignoredGroupNote) {}
        establishCombinedPaintOrder(root, scene, {text_elements: []});
      }
    } else if (action.action === "restore-live-text") {
      var textManifest = readJson(config.textManifestPath);
      restoreText(document, root, textManifest); establishCombinedPaintOrder(root, scene, textManifest);
    } else if (action.action === "audit") {
      return audit(document, root, scene, readJson(config.textManifestPath));
    } else fail("Unsupported playback action: " + action.action);
    return {status: "PASS", action: action.id};
  }
  function normalizedContent(value) { return String(value || "").replace(/\n/g, "\r"); }
  function manifestRuns(element) {
    if (element.runs && element.runs.length) return element.runs;
    return [{content: element.content || "", font_family: element.font_family || "Arial", font_style: element.font_style || "Regular", font_size: element.font_size || 12, baselineShift: element.baselineShift || element.baseline_shift || 0, horizontalScale: element.horizontalScale || element.horizontal_scale || 100, verticalScale: element.verticalScale || element.vertical_scale || 100, fill: element.fill || "#000000", tracking: element.tracking || 0, opacity: element.opacity === undefined ? 1 : element.opacity}];
  }
  function resolveFontStrict(run) {
    var postscript = String(run.font_postscript_name || "");
    if (postscript) { try { return app.textFonts.getByName(postscript); } catch (ignoredPostscript) { fail("Required font is missing: " + postscript); } }
    var family = String(run.font_family || "");
    if (!family) fail("Every text run requires font_family or font_postscript_name");
    var wantedStyle = String(run.font_style || "Regular").toLowerCase();
    for (var index = 0; index < app.textFonts.length; index += 1) {
      try { var candidate = app.textFonts[index]; if (String(candidate.family || "").toLowerCase() === family.toLowerCase() && String(candidate.style || "Regular").toLowerCase() === wantedStyle) return candidate; } catch (ignoredFont) {}
    }
    fail("Required font family/style is missing: " + family + " / " + wantedStyle);
  }
  function restoreText(document, root, manifest) {
    var elements = manifest.text_elements || [], createdCount = 0;
    for (var index = 0; index < elements.length; index += 1) {
      var element = elements[index], name = textName(element.id), existing = findNamedPageItem(root, name);
      if (existing !== null) continue;
      var normalized = String(element.coordinate_space || "pixel") === "normalized";
      var x = normalized ? Number(element.x) * Number(config.canvas.width) : Number(element.x);
      var y = normalized ? Number(element.y) * Number(config.canvas.height) : Number(element.y);
      var frame = document.textFrames.pointText(mapPoint(x, y, config.transform)); frame.name = name; frame.contents = normalizedContent(element.content);
      frame.move(root, ElementPlacement.PLACEATEND);
      var runs = manifestRuns(element), offset = 0;
      for (var runIndex = 0; runIndex < runs.length; runIndex += 1) {
        var run = runs[runIndex], length = normalizedContent(run.content).length, range = frame.textRange.characters[offset];
        if (length > 0) range = frame.textRange.characters[offset];
        for (var charIndex = 0; charIndex < length; charIndex += 1) {
          var character = frame.textRange.characters[offset + charIndex], attributes = character.characterAttributes;
          attributes.textFont = resolveFontStrict(run);
          var rawSize = Number(run.font_size || element.font_size || 12), normalizedSize = String(run.font_size_space || element.font_size_space || "pixel") === "normalized";
          attributes.size = (normalizedSize ? rawSize * Number(config.canvas.height) : rawSize) * Number(config.transform.scale);
          attributes.baselineShift = Number(run.baselineShift || 0) * Number(config.transform.scale); attributes.horizontalScale = Number(run.horizontalScale || 100); attributes.verticalScale = Number(run.verticalScale || 100); attributes.tracking = Number(run.tracking || 0); attributes.fillColor = rgb(run.fill || element.fill || "#000000");
        }
        offset += length;
      }
      var anchor = String(element.text_anchor || "start");
      if (anchor === "middle") frame.paragraphs[0].paragraphAttributes.justification = Justification.CENTER;
      else if (anchor === "end") frame.paragraphs[0].paragraphAttributes.justification = Justification.RIGHT;
      else frame.paragraphs[0].paragraphAttributes.justification = Justification.LEFT;
      frame.opacity = Number(element.opacity === undefined ? 1 : element.opacity) * 100;
      if (Number(element.rotation || 0) !== 0) frame.rotate(-Number(element.rotation));
      try { frame.note = jsonStringify({job_id: config.jobId, text_manifest_id: element.id, semantic_id: "editable_text"}); } catch (ignoredTextNote) {}
      createdCount += 1;
    }
    return createdCount;
  }
  function establishCombinedPaintOrder(root, scene, manifest) {
    var entries = [], index, item, order;
    for (index = 0; index < scene.objects.length; index += 1) {
      item = findNamedPageItem(root, objectName(scene.objects[index].id));
      if (item !== null) entries.push({item: item, order: Number(scene.objects[index].paint_order), tie: "p" + scene.objects[index].id});
    }
    var elements = manifest.text_elements || [];
    for (index = 0; index < elements.length; index += 1) {
      item = findNamedPageItem(root, textName(elements[index].id));
      order = elements[index].paint_order === undefined || elements[index].paint_order === null ? 1000000000 + index : Number(elements[index].paint_order);
      if (item !== null) entries.push({item: item, order: order, tie: "t" + elements[index].id});
    }
    entries.sort(function (left, right) { if (left.order !== right.order) return left.order - right.order; return left.tie < right.tie ? -1 : (left.tie > right.tie ? 1 : 0); });
    for (index = 0; index < entries.length; index += 1) {
      entries[index].item.zOrder(ZOrderMethod.BRINGTOFRONT);
      // Order the physical group as well as its children. Groups were created
      // at the front and must not escape their contiguous source paint interval.
      var parent = entries[index].item.parent;
      if (parent !== root && parent.typename === "GroupItem") parent.zOrder(ZOrderMethod.BRINGTOFRONT);
    }
    var attribution = findNamedGroup(root, "FESILENT_ATTRIBUTION_" + safeName(config.jobId)); if (attribution !== null) attribution.zOrder(ZOrderMethod.BRINGTOFRONT);
  }
  function audit(document, root, scene, manifest) {
    var missing = [], hidden = [], geometryErrors = [], index, item, transientCount = 0, attributionCount = 0;
    for (index = 0; index < scene.objects.length; index += 1) {
      item = findNamedPageItem(root, objectName(scene.objects[index].id));
      if (item === null) missing.push(scene.objects[index].id); else {
        if (item.hidden) hidden.push(scene.objects[index].id);
        var source = scene.objects[index], targets = appearanceTargets(item);
        if (targets.length !== source.paths.length) geometryErrors.push(source.id + ':subpaths');
        else for (var pi = 0; pi < targets.length; pi += 1) {
          var expected = commandPoints(source.paths[pi]), actual = targets[pi];
          if (actual.pathPoints.length !== expected.length || actual.closed !== source.closed) geometryErrors.push(source.id + ':anchors/closure');
          else for (var ai = 0; ai < expected.length; ai += 1) {
            var fields = ['anchor', 'leftDirection', 'rightDirection'], keys = ['anchor', 'left', 'right'];
            for (var fi = 0; fi < fields.length; fi += 1) {
              var wanted = mapPoint(expected[ai][keys[fi]][0], expected[ai][keys[fi]][1], config.transform);
              var got = actual.pathPoints[ai][fields[fi]];
              if (Math.abs(got[0]-wanted[0]) > .002 || Math.abs(got[1]-wanted[1]) > .002) geometryErrors.push(source.id + ':handles');
            }
          }
        }
      }
    }
    var missingText = [];
    for (index = 0; index < (manifest.text_elements || []).length; index += 1) if (findNamedPageItem(root, textName(manifest.text_elements[index].id)) === null) missingText.push(manifest.text_elements[index].id);
    var rasterCount = 0;
    try { rasterCount += root.rasterItems.length; } catch (ignoredRaster) {}
    try { rasterCount += root.placedItems.length; } catch (ignoredPlaced) {}
    try { rasterCount += root.pluginItems.length; } catch (ignoredPlugin) {}
    var allItems = collectPageItems(root, []);
    for (index = 0; index < allItems.length; index += 1) {
      try {
        if (String(allItems[index].name).indexOf("FESILENT_DRAFT__") === 0) transientCount += 1;
        if (String(allItems[index].name) === "FESILENT_ATTRIBUTION_TEXT_" + safeName(config.jobId)) attributionCount += 1;
        if (allItems[index].typename === 'RasterItem' || allItems[index].typename === 'PlacedItem' || allItems[index].typename === 'PluginItem') rasterCount += 1;
      } catch (ignoredAuditItem) {}
    }
    var occlusionErrors = [];
    var unexpectedPaths = [], nativeCounts = {}, expectedPaths = {};
    for (index = 0; index < scene.objects.length; index += 1)
      expectedPaths[objectName(scene.objects[index].id)] = true;
    for (index = 0; index < allItems.length; index += 1) {
      var nativeItem = allItems[index];
      if (nativeItem.typename !== 'PathItem' && nativeItem.typename !== 'CompoundPathItem') continue;
      if (nativeItem.parent.typename === 'CompoundPathItem') continue;
      var nativeName = String(nativeItem.name);
      nativeCounts[nativeName] = (nativeCounts[nativeName] || 0) + 1;
      if (!expectedPaths[nativeName] || nativeCounts[nativeName] > 1) unexpectedPaths.push(nativeName);
    }
    function ancestry(pathId) {
      var node = findNamedPageItem(root, objectName(pathId)), parents = [];
      while (node && node.name !== root.name) { parents.unshift(node); node = node.parent; }
      return node ? parents : [];
    }
    function isBehind(backId, frontId) {
      var back = ancestry(backId), front = ancestry(frontId), i = 0;
      while (i < back.length && i < front.length && back[i].name === front[i].name) i += 1;
      if (i >= back.length || i >= front.length) return false;
      var siblings = back[i].parent.pageItems;
      for (var j = 0; j < siblings.length; j += 1) {
        if (siblings[j].name === front[i].name) return true;
        if (siblings[j].name === back[i].name) return false;
      }
      return false;
    }
    var relations = scene.occlusions || [];
    for (index = 0; index < relations.length; index += 1) {
      var relation = relations[index];
      for (var bi = 0; bi < relation.back_ids.length; bi += 1) {
        for (var fj = 0; fj < relation.front_ids.length; fj += 1) {
          if (!isBehind(relation.back_ids[bi], relation.front_ids[fj]))
            occlusionErrors.push([relation.back_ids[bi], relation.front_ids[fj]]);
        }
      }
    }
    var report = {schema_version: "1.0", status: missing.length || hidden.length || missingText.length || rasterCount || transientCount || attributionCount !== 1 ? "FAIL" : "PASS", scene_id: scene.scene_id, expected_paths: scene.objects.length, missing_paths: missing, hidden_paths: hidden, expected_text_frames: (manifest.text_elements || []).length, missing_text_frames: missingText, unexpected_raster_nodes: rasterCount, remaining_transient_objects: transientCount, attribution_count: attributionCount, powerpoint_runtime: false};
    report.geometry_errors = geometryErrors;
    report.occlusion_relations_checked = relations.length;
    report.occlusion_errors = occlusionErrors;
    report.unexpected_or_duplicate_paths = unexpectedPaths;
    if (geometryErrors.length || occlusionErrors.length || unexpectedPaths.length) report.status = 'FAIL';
    if (config.auditReportPath) writeText(config.auditReportPath, jsonStringify(report));
    if (report.status !== "PASS") fail("Native Illustrator audit failed");
    return report;
  }
  function renderCompleteScene(document, parent, scene, manifest) {
    var previousTransform = config.transform, index;
    config.transform = {scale: 1, origin_left: 0, origin_top: Number(scene.coordinate_system.height)};
    for (index = 0; index < scene.objects.length; index += 1) { var item = createPathObject(document, parent, scene.objects[index], false, false); applyStyle(document, item, scene.objects[index].style, scene.objects[index].id); }
    restoreText(document, parent, manifest);
    config.transform = previousTransform;
  }

  try {
    var scene = readJson(config.scenePath), plan = readJson(config.planPath), document, root, result;
    if (scene.schema_version !== "native-illustrator-scene-1.0") fail("Unsupported native Illustrator scene schema");
    if (plan.schema_version !== "native-illustrator-playback-1.0" || plan.scene_hash !== scene.scene_hash) fail("Scene/playback identity mismatch");
    if (config.operation === "action") {
      document = findDocument(config.targetDocumentName); document.activate(); root = ensureRoot(document); ensureAttribution(document, root);
      result = applyAction(document, root, scene, plan, findAction(plan, config.actionId));
      app.redraw();
      return "OK|" + jsonStringify(result);
    }
    if (config.operation === "save") {
      document = findDocument(config.targetDocumentName); document.saveAs(new File(config.outputAiPath), new IllustratorSaveOptions());
      return "OK|saved=" + config.outputAiPath;
    }
    if (config.operation === "qa-export") {
      var original = app.documents.length ? app.activeDocument : null, qa = null, saved = null;
      try {
        // Audit actual target artwork, not a fresh rendering of its recipe.
        if (config.savedCopyPath) saved = app.open(new File(config.savedCopyPath));
        var targetDoc = saved || findDocument(config.targetDocumentName);
        var targetRoot = findNamedGroup(targetDoc, config.rootName);
        if (!targetRoot) fail("Actual target job group missing for QA");
        if (saved) audit(saved, targetRoot, scene, readJson(config.textManifestPath));
        qa = app.documents.add(DocumentColorSpace.RGB, Number(scene.coordinate_system.width), Number(scene.coordinate_system.height));
        var bounds = targetRoot.geometricBounds;
        var qaRoot = targetRoot.duplicate(qa.layers[0], ElementPlacement.PLACEATBEGINNING);
        var inverse = 1 / Number(config.transform.scale);
        qaRoot.resize(inverse * 100, inverse * 100, true, true, true, true, inverse * 100, Transformation.TOPLEFT);
        var desiredLeft = (bounds[0] - Number(config.transform.origin_left)) * inverse;
        var desiredTop = Number(scene.coordinate_system.height) - (Number(config.transform.origin_top) - bounds[1]) * inverse;
        var copiedBounds = qaRoot.geometricBounds;
        qaRoot.translate(desiredLeft - copiedBounds[0], desiredTop - copiedBounds[1]);
        var qaCredit = findNamedGroup(qaRoot, "FESILENT_ATTRIBUTION_" + safeName(config.jobId));
        if (qaCredit) qaCredit.remove(); // Source fidelity is measured without added attribution.
        // Optional edit experiments affect only this disposable copy of actual
        // native objects. Never edit the user's target to perform a destructive QA.
        if (config.qaEdit) {
          var edited = config.qaEdit.semantic_id ? findNamedGroup(qaRoot, 'FESILENT_SEMANTIC__' + safeName(config.qaEdit.semantic_id)) : findNamedPageItem(qaRoot, objectName(config.qaEdit.object_id));
          if (!edited) fail('QA edit object missing');
          if (config.qaEdit.kind === 'hide') edited.hidden = true;
          else if (config.qaEdit.kind === 'move') edited.translate(Number(config.qaEdit.dx), -Number(config.qaEdit.dy));
          else if (config.qaEdit.kind === 'recolor') {
            if (!edited.filled) fail('QA recolor requires a filled object');
            edited.fillColor = rgb(config.qaEdit.color);
          } else fail('Unsupported QA edit');
        }
        var png = new ExportOptionsPNG24(); png.antiAliasing = true; png.transparency = true; png.artBoardClipping = true; png.horizontalScale = 100; png.verticalScale = 100;
        qa.exportFile(new File(config.qaPngPath), ExportType.PNG24, png);
        return "OK|qa=" + config.qaPngPath;
      } finally {
        try { if (qa) qa.close(SaveOptions.DONOTSAVECHANGES); } catch (ignoredClose) {}
        try { if (saved) saved.close(SaveOptions.DONOTSAVECHANGES); } catch (ignoredSavedClose) {}
        try { if (original) original.activate(); } catch (ignoredActivate) {}
      }
    }
    fail("Unsupported native Illustrator operation: " + config.operation);
  } catch (error) {
    return "ERROR|" + String(error) + "|line=" + error.line;
  }
})();
