(function () {
  var config = FESILENT_SEMANTIC_EDITOR_CONFIG;
  function fail(message) { throw new Error(message); }
  function directChildren(group) {
    var result = [];
    for (var index = group.pageItems.length - 1; index >= 0; index -= 1) {
      var item = group.pageItems[index];
      try { if (item.parent === group) result.push(item); } catch (ignoredParent) {}
    }
    return result;
  }
  function metadata(item) {
    try {
      if (!item.note) return null;
      var value = eval("(" + item.note + ")");
      return value && value.semantic_object_id ? value : null;
    } catch (ignoredNote) { return null; }
  }
  function findRoot(document) {
    var requested = String(config.rootGroupName || "");
    for (var index = 0; index < document.groupItems.length; index += 1) {
      var candidate = document.groupItems[index];
      if (requested && candidate.name === requested) return candidate;
      if (!requested && candidate.name.indexOf("FESILENT_REFERENCE_JOB_") === 0) return candidate;
    }
    return null;
  }
  function findContent(root) {
    for (var index = 0; index < root.groupItems.length; index += 1) {
      var candidate = root.groupItems[index];
      if (candidate.name.indexOf("FESILENT_REFERENCE_CONTENT_") === 0) return candidate;
    }
    return null;
  }
  function quote(value) {
    return '"' + String(value).replace(/\\/g, "\\\\").replace(/"/g, '\\"') + '"';
  }
  try {
    if (app.documents.length < 1) fail("An open Illustrator document is required");
    var document = app.activeDocument;
    var root = findRoot(document);
    if (!root) fail("No fesilent reference-fidelity job group was found in the active document");
    var content = findContent(root);
    if (!content) fail("The fesilent semantic content group is missing");
    var items = directChildren(content);
    var action = String(config.action || "list").toLowerCase();
    if (action === "list") {
      var counts = {};
      for (var listIndex = 0; listIndex < items.length; listIndex += 1) {
        var listed = metadata(items[listIndex]);
        if (!listed) continue;
        counts[listed.semantic_object_id] = Number(counts[listed.semantic_object_id] || 0) + 1;
      }
      var keys = [];
      for (var key in counts) if (counts.hasOwnProperty(key)) keys.push(key);
      keys.sort();
      var parts = [];
      for (var keyIndex = 0; keyIndex < keys.length; keyIndex += 1) parts.push(quote(keys[keyIndex]) + ":" + counts[keys[keyIndex]]);
      return "OK|action=list|root=" + root.name + "|objects={" + parts.join(",") + "}";
    }
    var semanticId = String(config.semanticObjectId || "");
    if (!semanticId) fail("semanticObjectId is required for action " + action);
    if (action === "select") document.selection = null;
    var matched = 0;
    var affected = 0;
    for (var itemIndex = 0; itemIndex < items.length; itemIndex += 1) {
      var item = items[itemIndex];
      var itemMetadata = metadata(item);
      if (!itemMetadata || itemMetadata.semantic_object_id !== semanticId) continue;
      matched += 1;
      if (action === "select") {
        try { item.selected = true; affected += 1; } catch (ignoredSelect) {}
      } else if (action === "hide") {
        item.hidden = true; affected += 1;
      } else if (action === "show") {
        item.hidden = false; affected += 1;
      } else if (action === "lock") {
        item.locked = true; affected += 1;
      } else if (action === "unlock") {
        item.locked = false; affected += 1;
      } else if (action === "move") {
        item.translate(Number(config.dx || 0), -Number(config.dy || 0)); affected += 1;
      } else {
        fail("Unsupported semantic editor action: " + action);
      }
    }
    app.redraw();
    return "OK|action=" + action + "|semantic_object_id=" + semanticId + "|matched=" + matched + "|affected=" + affected + "|root=" + root.name;
  } catch (error) {
    return "ERROR|" + error.message + "|line=" + error.line;
  }
})();
