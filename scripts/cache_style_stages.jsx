/* ES3: temporary appearance on the SAME path; no duplicate geometry. */
var FesilentCacheStages = (function () {
    function begin(item) {
        if (item.typename !== 'PathItem' || item.clipping || !item.filled) return null;
        var state = {item:item, filled:item.filled, stroked:item.stroked,
            fillColor:item.fillColor, strokeColor:item.strokeColor, strokeWidth:item.strokeWidth};
        try {
            item.filled=false;
            if (!state.stroked) {
                var color=new RGBColor();color.red=90;color.green=100;color.blue=110;
                item.strokeColor=color;item.strokeWidth=0.65;item.stroked=true;
            }
        } catch(e) { restore(state); throw e; }
        return state;
    }
    function restore(state) {
        if (!state) return;
        var item=state.item;
        item.fillColor=state.fillColor;item.strokeColor=state.strokeColor;
        item.strokeWidth=state.strokeWidth;
        item.filled=state.filled;item.stroked=state.stroked;
    }
    return {begin:begin, restore:restore};
}());
