/* CFG is a literal injected by the trusted local PowerShell runner, not eval. */
(function () {
    function exportPNG(doc, path) {
        var o=new ExportOptionsPNG24();o.artBoardClipping=true;o.transparency=true;
        o.horizontalScale=100;o.verticalScale=100;
        doc.exportFile(new File(path),ExportType.PNG24,o);
    }
    function forbidden(doc) {
        for(var i=0;i<doc.pageItems.length;i++) {
            var t=doc.pageItems[i].typename;
            if(t==="RasterItem"||t==="PlacedItem"||t==="NonNativeItem"||t==="PluginItem")throw Error("Forbidden artwork: "+t);
        }
    }
    function size(doc) {
        var r=doc.artboards[0].artboardRect;
        if(Math.abs(r[2]-r[0]-CFG.canvas[0])>.01||Math.abs(r[1]-r[3]-CFG.canvas[1])>.01)throw Error("Canonical board mismatch");
        return r;
    }
    function findExact(container,name) {
        var found=null,count=0;
        for(var i=0;i<container.pageItems.length;i++)if(String(container.pageItems[i].name)===name){found=container.pageItems[i];count++;}
        if(count!==1)throw Error("Expected exactly one replacement target "+name+", found "+count);
        return found;
    }
    function mapPoint(point) { return [Number(point[0]),CFG.canvas[1]-Number(point[1])]; }
    function commandPoints(commands) {
        var points=[];
        for(var i=0;i<commands.length;i++) {
            var c=commands[i];if(c.cmd==="Z")continue;
            var p={anchor:[Number(c.x),Number(c.y)],left:null,right:null};p.left=[p.anchor[0],p.anchor[1]];p.right=[p.anchor[0],p.anchor[1]];
            if(c.cmd==="C") {if(!points.length)throw Error("C cannot begin clip path");points[points.length-1].right=[Number(c.c1x),Number(c.c1y)];p.left=[Number(c.c2x),Number(c.c2y)];}
            else if(c.cmd!=="M"&&c.cmd!=="L")throw Error("Unsupported clip command");
            points.push(p);
        }
        if(commands.length&&commands[commands.length-1].cmd==="Z"&&points.length>1){var last=points[points.length-1],first=points[0];if(last.anchor[0]===first.anchor[0]&&last.anchor[1]===first.anchor[1]){first.left=last.left;points.pop();}}
        return points;
    }
    function populateClip(path,commands) {
        var pts=commandPoints(commands),anchors=[];
        for(var i=0;i<pts.length;i++)anchors.push(mapPoint(pts[i].anchor));
        path.setEntirePath(anchors);path.closed=true;
        for(var j=0;j<pts.length;j++){var d=path.pathPoints[j];d.anchor=mapPoint(pts[j].anchor);d.leftDirection=mapPoint(pts[j].left);d.rightDirection=mapPoint(pts[j].right);d.pointType=(pts[j].left[0]!==pts[j].anchor[0]||pts[j].left[1]!==pts[j].anchor[1]||pts[j].right[0]!==pts[j].anchor[0]||pts[j].right[1]!==pts[j].anchor[1])?PointType.SMOOTH:PointType.CORNER;}
    }
    var original=app.documents.length?app.activeDocument:null, source=null, target=null;
    var dir=CFG.output_dir,groups=[],hidden=[],stage="open";
    try {
        source=app.open(new File(CFG.mesh_source));
        forbidden(source);
        if(source.meshItems.length!==CFG.objects.length)throw Error("Mesh count mismatch");
        if(source.pageItems.length!==source.meshItems.length)throw Error("Scaffold contains unexpected extra artwork");
        target=app.open(new File(CFG.baseline_copy));var board=size(target);
        if(Math.abs(board[0])>.01||Math.abs(board[1]-CFG.canvas[1])>.01)throw Error("Pilot requires canonical-origin baseline");
        forbidden(target);
        for(var i=0;i<target.textFrames.length;i++) {
            var t=target.textFrames[i];
            if(t.name.indexOf("FESILENT_ATTRIBUTION_")===0){hidden.push(t);t.hidden=true;}
        }
        exportPNG(target,dir+"/before.png");
        var replacements=[],preserved=CFG.preserve_targets||[];
        if(CFG.transactional_replacement) {
            if(CFG.objects.length!==1)throw Error("Transactional v2 supports one replacement object");
            for(var v=0;v<preserved.length;v++) {var keep=findExact(target,preserved[v].expected_name);if(String(keep.note)!==String(preserved[v].expected_note))throw Error("Preserve target metadata mismatch: "+preserved[v].object_id);}
            for(var u=0;u<CFG.objects.length;u++) {var rep=CFG.objects[u].replacement,old=findExact(target,rep.expected_name);if(String(old.note)!==String(rep.expected_note))throw Error("Replacement metadata mismatch: "+rep.object_id);replacements.push(old);old.hidden=true;}
            exportPNG(target,dir+"/underlay.png");
            for(var uh=0;uh<replacements.length;uh++)replacements[uh].hidden=false;
        }
        for(var k=0;k<CFG.objects.length;k++) {
            var item=CFG.objects[k],b=item.bbox,match=null;
            for(var m=0;m<source.meshItems.length;m++) {
                var q=source.meshItems[m],r=q.geometricBounds;
                if(Math.abs(r[0]-b[0])<.02&&Math.abs(r[1]-(CFG.canvas[1]-b[1]))<.02&&Math.abs(r[2]-b[0]-b[2])<.02&&Math.abs(r[3]-(CFG.canvas[1]-b[1]-b[3]))<.02) {
                    if(match)throw Error("Ambiguous mesh bounds");match=q;
                }
            }
            if(!match)throw Error("Unmatched mesh "+item.id);
            stage="group "+item.id;
            var oldTarget=CFG.transactional_replacement?replacements[k]:null;
            var parent=oldTarget?oldTarget.parent:target;
            var group=parent.groupItems.add();group.name=oldTarget?item.replacement.expected_name:"FESILENT_MESH_"+item.id;
            group.note=oldTarget?item.replacement.expected_note:"Source-sampled composite appearance unit; not recovered physical material";
            if(oldTarget)group.move(oldTarget,ElementPlacement.PLACEBEFORE);
            stage="duplicate "+item.id;
            var mesh=match.duplicate(target,ElementPlacement.PLACEATEND);mesh.move(group,ElementPlacement.PLACEATEND);mesh.name=item.id;
            // Illustrator re-centers cross-document duplication using document
            // origins; pin the native mesh back to its canonical bounding box.
            var actual=mesh.geometricBounds;
            mesh.translate(b[0]-actual[0],CFG.canvas[1]-b[1]-actual[1]);
            actual=mesh.geometricBounds;
            if(Math.abs(actual[0]-b[0])>.02||Math.abs(actual[1]-(CFG.canvas[1]-b[1]))>.02||Math.abs(actual[2]-b[0]-b[2])>.02||Math.abs(actual[3]-(CFG.canvas[1]-b[1]-b[3]))>.02)throw Error("Transferred mesh transform mismatch");
            var clip=group.pathItems.add(),points=[];
            stage="clip "+item.id;
            if(item.clip_path)populateClip(clip,item.clip_path);
            else {for(var p=0;p<item.clip_polygon.length;p++)points.push([item.clip_polygon[p][0],CFG.canvas[1]-item.clip_polygon[p][1]]);clip.setEntirePath(points);clip.closed=true;}
            clip.filled=false;clip.stroked=false;clip.clipping=true;
            clip.zOrder(ZOrderMethod.BRINGTOFRONT);group.clipped=true;groups.push(group);
            if(oldTarget){oldTarget.remove();if(findExact(target,item.replacement.expected_name)!==group)throw Error("Replacement identity was not preserved");}
        }
        stage="export after";forbidden(target);exportPNG(target,dir+"/after.png");
        for(var k=0;k<groups.length;k++) {
            groups[k].hidden=true;exportPNG(target,dir+"/hide-"+CFG.objects[k].id+".png");groups[k].hidden=false;
        }
        groups[0].translate(8,0);exportPNG(target,dir+"/move.png");groups[0].translate(-8,0);
        for(var pv=0;pv<preserved.length;pv++){var preservedItem=findExact(target,preserved[pv].expected_name);preservedItem.hidden=true;exportPNG(target,dir+"/hide-preserved-"+preserved[pv].object_id+".png");preservedItem.hidden=false;}
        exportPNG(target,dir+"/restored.png");
        for(var i=0;i<hidden.length;i++){hidden[i].hidden=false;hidden[i].zOrder(ZOrderMethod.BRINGTOFRONT);}
        var save=new IllustratorSaveOptions();save.pdfCompatible=true;
        target.saveAs(new File(dir+"/candidate.ai"),save);
        target.close(SaveOptions.DONOTSAVECHANGES);target=null;
        target=app.open(new File(dir+"/candidate.ai"));size(target);forbidden(target);
        for(var i=0;i<target.textFrames.length;i++)if(target.textFrames[i].name.indexOf("FESILENT_ATTRIBUTION_")===0)target.textFrames[i].hidden=true;
        exportPNG(target,dir+"/reopened.png");
        var result="mesh="+target.meshItems.length+";raster="+target.rasterItems.length+";placed="+target.placedItems.length;
        target.close(SaveOptions.DONOTSAVECHANGES);target=null;
        return result;
    } catch(error) {throw Error(stage+": "+error.message);
    } finally {
        try{if(target)target.close(SaveOptions.DONOTSAVECHANGES);}catch(ignore){}
        try{if(source)source.close(SaveOptions.DONOTSAVECHANGES);}catch(ignore){}
        try{if(original)original.activate();}catch(ignore){}
    }
})();
