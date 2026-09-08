/* Existing native artwork transfer only. No tracing, JSON geometry conversion or eval parsing. */
(function () {
    var c = FESILENT_VECTOR_CACHE_CONFIG, source = null, target = null, report = {}, temporaryStyles = {};
    function fail(s) { throw new Error(s); }
    function quote(s) { return '"' + String(s).replace(/\\/g, '\\\\').replace(/"/g, '\\"').replace(/\r/g, '\\r').replace(/\n/g, '\\n').replace(/\t/g, '\\t') + '"'; }
    function json(v) {
        if (v === null) return 'null';
        if (typeof v === 'string') return quote(v);
        if (typeof v !== 'object') return String(v);
        var a = [], k;
        if (v instanceof Array) { for (k=0;k<v.length;k++) a.push(json(v[k])); return '['+a.join(',')+']'; }
        for (k in v) if (v.hasOwnProperty(k)) a.push(quote(k)+':'+json(v[k]));
        return '{'+a.join(',')+'}';
    }
    function audit(doc) {
        var counts = {}, texts = [], geometry = [], i, p, r=doc.artboards[0].artboardRect;
        function xy(v) {return [Math.round((v[0]-r[0])*10000)/10000,Math.round((r[1]-v[1])*10000)/10000];}
        for (i=0;i<doc.pageItems.length;i++) {
            p=doc.pageItems[i];
            if (p.name === 'FESILENT_CACHE_ATTRIBUTION') continue;
            if (p.typename === 'RasterItem' || p.typename === 'PlacedItem' || p.typename === 'PluginItem' || p.typename === 'SymbolItem') fail('Unsupported native item: '+p.typename);
            if (p.hidden || p.locked) fail('Hidden/locked source or final artwork');
            counts[p.typename]=(counts[p.typename] || 0)+1;
            if(p.typename==='PathItem') {
                var nodes=[];
                for(var n=0;n<p.pathPoints.length;n++) {
                    var node=p.pathPoints[n];nodes.push([xy(node.anchor),xy(node.leftDirection),xy(node.rightDirection)]);
                }
                geometry.push({name:p.name,closed:p.closed,opacity:p.opacity,nodes:nodes});
            }
        }
        for(i=0;i<doc.textFrames.length;i++) {
            p=doc.textFrames[i]; if(p.name === 'FESILENT_CACHE_ATTRIBUTION') continue;
            var runs=[];
            for(var j=0;j<p.characters.length;j++) {
                var ca=p.characters[j].characterAttributes, font=ca.textFont.name;
                if(!contains(c.fonts,font)) fail('Undeclared font: '+font);
                runs.push([p.characters[j].contents,font,ca.size,ca.baselineShift]);
            }
            texts.push({name:p.name,contents:p.contents,runs:runs});
        }
        texts.sort(function(a,b){return a.name<b.name?-1:a.name>b.name?1:0;});
        return {counts:counts,texts:texts,geometry:geometry};
    }
    function contains(a,v) { for(var i=0;i<a.length;i++) if(a[i]===v)return true; return false; }
    function png(doc,name) {
        doc.activate(); var o=new ExportOptionsPNG24(); o.artBoardClipping=true;
        o.transparency=true; o.antiAliasing=true; o.horizontalScale=100; o.verticalScale=100;
        doc.exportFile(new File(c.output+'/'+name+'.png'),ExportType.PNG24,o);
    }
    try {
        for(var f=0;f<c.fonts.length;f++) app.textFonts.getByName(c.fonts[f]);
        source=app.open(new File(c.source));
        if(source.artboards.length!==1 || source.documentColorSpace!==DocumentColorSpace.RGB) fail('Cache requires one RGB artboard');
        var rect=source.artboards[0].artboardRect;
        if(Math.abs(rect[2]-rect[0]-c.canvas.width)>.01 || Math.abs(rect[1]-rect[3]-c.canvas.height)>.01) fail('Canonical canvas mismatch after import');
        // This first adapter refuses layer-level appearance and multi-layer assets.
        // They need an authored appearance-atomic container, not implicit flattening.
        if(source.layers.length!==1) fail('Cache requires a single authored layer');
        var layer=source.layers[0];
        if(!layer.visible || layer.locked || layer.opacity!==100 || layer.blendingMode!==BlendModes.NORMAL) fail('Unsupported layer appearance');
        var originals=[], direct=[];
        for(var i=0;i<layer.pageItems.length;i++) if(layer.pageItems[i].parent===layer) direct.push(layer.pageItems[i]);
        if(direct.length!==c.units.length) fail('Units must cover every direct source item exactly once');
        for(i=0;i<c.units.length;i++) {
            var item=direct[direct.length-1-i];
            if(item.name!==c.units[i].id) fail('Source name/paint order mismatch: '+c.units[i].id+' got '+item.name);
            function hasText(p) {
                if(p.typename==='TextFrame')return true;
                if(p.typename==='GroupItem')for(var q=0;q<p.pageItems.length;q++)if(hasText(p.pageItems[q]))return true;
                return false;
            }
            if(hasText(item)!==(c.units[i].role==='text'))fail('Text role mismatch: '+item.name);
            originals.push(item);
        }
        report.source=audit(source); png(source,'baseline');
        var nativeOptions=new IllustratorSaveOptions();nativeOptions.pdfCompatible=true;
        source.saveAs(new File(c.output+'/native-cache.ai'),nativeOptions);
        target=app.documents.add(DocumentColorSpace.RGB,c.canvas.width,c.canvas.height);
        var dest=target.layers[0];dest.name='FESILENT_VECTOR_CONTENT';
        var credit=dest.textFrames.add();credit.name='FESILENT_CACHE_ATTRIBUTION';
        credit.contents='小红书：费思量';credit.textRange.characterAttributes.size=10;
        var board=target.artboards[0].artboardRect;
        credit.left=board[2]-credit.width-8;credit.top=board[3]+18;app.redraw();
        var copies={}, deltaX=board[0]-rect[0],deltaY=board[1]-rect[1];
        for(i=0;i<originals.length;i++) {
            var copy=originals[i].duplicate(dest,ElementPlacement.PLACEATBEGINNING);
            copy.translate(deltaX,deltaY);copy.hidden=true;copies[c.units[i].id]=copy;
        }
        credit.zOrder(ZOrderMethod.BRINGTOFRONT);
        report.steps=[];var started=new Date().getTime();
        report.playback_mode=c.playback_mode;report.atomic_units=[];
        for(i=0;i<c.actions.length;i++) {
            var action=c.actions[i],id=action.id,stage=action.stage;
            if(c.playback_mode==='instant' && stage==='contour')continue;
            if(stage==='contour') {
                temporaryStyles[id]=FesilentCacheStages.begin(copies[id]);
                if(!temporaryStyles[id]) {report.atomic_units.push(id);continue;}
            } else {
                FesilentCacheStages.restore(temporaryStyles[id]);delete temporaryStyles[id];
                if(!contains(c.contour_ids,id))report.atomic_units.push(id);
            }
            copies[id].hidden=false;target.activate();app.redraw();
            report.steps.push({id:id,stage:stage,elapsed_ms:new Date().getTime()-started});
            if(c.record_frames) png(target,'frame-'+('0000'+i).slice(-4));
            if(c.delay_ms) $.sleep(c.delay_ms);
        }
        report.destination=audit(target);
        if(json(report.source)!==json(report.destination)) fail('Native object/text audit differs after transfer');
        credit.hidden=true;try{png(target,'final');}finally{credit.hidden=false;}
        target.saveAs(new File(c.output+'/result.ai'),nativeOptions);
        var saved=new File(c.output+'/result.ai'), reopened=null;
        if(!saved.copy(c.output+'/reopen-check.ai')) fail('Cannot create isolated reopen copy');
        try {
            reopened=app.open(new File(c.output+'/reopen-check.ai'));
            report.reopened=audit(reopened);
            if(json(report.source)!==json(report.reopened)) fail('Reopened structure/text differs');
            for(var t=0;t<reopened.textFrames.length;t++) if(reopened.textFrames[t].name==='FESILENT_CACHE_ATTRIBUTION') reopened.textFrames[t].hidden=true;
            png(reopened,'reopened');
        } finally {if(reopened)reopened.close(SaveOptions.DONOTSAVECHANGES);}
        report.transfer_status='STRUCTURE_PASSED_RENDER_COMPARISON_PENDING';
        report.reference_fidelity='NOT_ASSESSED';report.elapsed_ms=new Date().getTime()-started;
        report.semantic_scope='declared-cache-units; not inferred anatomy';
        source.close(SaveOptions.DONOTSAVECHANGES);source=null;
        target.activate();return 'OK|'+json(report);
    } catch(e) {
        for(var pending in temporaryStyles)if(temporaryStyles.hasOwnProperty(pending)) {
            try{FesilentCacheStages.restore(temporaryStyles[pending]);}catch(restoreError){report.restore_error=String(restoreError);}
        }
        report.transfer_status='FAIL';report.error=String(e);
        // Partial new documents remain inspectable. Never retry partial copying.
        return 'ERROR|'+json(report);
    }
}());
