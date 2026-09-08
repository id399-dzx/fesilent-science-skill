// Run with Node; exercises ES3 appearance helper without an Illustrator dependency.
const fs = require('fs'), vm = require('vm'), assert = require('assert');
const scope = {RGBColor: function () {}};
vm.createContext(scope);
vm.runInContext(fs.readFileSync(__dirname + '/cache_style_stages.jsx', 'utf8'), scope);
const stages = scope.FesilentCacheStages;
for (const stroked of [true, false]) {
    const gradient = {typename:'GradientColor', matrix:[1,0,0,1,12,34]};
    const item = {typename:'PathItem', clipping:false, filled:true, stroked,
        fillColor:gradient, strokeColor:{typename:'NoColor'}, strokeWidth:2,
        opacity:40, blendingMode:'MULTIPLY', nodes:[1,2,3], parent:'same-parent'};
    const before = {...item};
    const state = stages.begin(item);
    assert.strictEqual(state.item, item);
    assert.strictEqual(item.filled, false);
    assert.strictEqual(item.stroked, true);
    stages.restore(state);
    assert.deepStrictEqual(item, before);
    assert.strictEqual(item.fillColor, gradient);
}
for (const item of [{typename:'GroupItem'}, {typename:'MeshItem'},
    {typename:'PathItem', clipping:true}, {typename:'PathItem',filled:false}]) {
    const before = {...item};assert.strictEqual(stages.begin(item), null);
    assert.deepStrictEqual(item,before);
}
// Setter failure after fill was disabled must restore the original appearance.
let width=2, once=true;
const failing={typename:'PathItem',filled:true,stroked:false,fillColor:{},strokeColor:{}};
Object.defineProperty(failing,'strokeWidth',{get(){return width;},set(v){
    if(v===0.65 && once){once=false;throw Error('simulated Illustrator setter failure');}width=v;
}});
assert.throws(()=>stages.begin(failing),/setter failure/);
assert.strictEqual(failing.filled,true);assert.strictEqual(failing.stroked,false);
assert.strictEqual(width,2);
console.log('PASS: same-path style restore, gradient identity, complex-unit exclusion, error rollback');
