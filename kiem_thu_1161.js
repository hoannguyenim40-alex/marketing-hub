// Run the actual picker and both mappings in a minimal, network-free DOM.
const assert = require("node:assert/strict");
const source = require("node:fs").readFileSync("marketing-hub/page.html", "utf8");
const start = source.indexOf("function radarPostPicker(");
const end = source.indexOf("function drawContent(", start);
assert(start > 0 && end > start);
function Option(text, value) { Object.assign(this, {text, value}); }
const el = (tag, attrs, ...children) => ({
  tag, ...attrs, children, setCustomValidity(message) { this.error = message; }
});
const a = {id:1, product:"A", url:"https://test.invalid/A", period:7, confirmed:1,
           orders:8, commission:50000, views:200, hours:2, cost:5000};
const b = {...a, id:2, product:"B", url:"https://test.invalid/B",
           orders:null, commission:null, views:null, cost:1000, hours:1};
const zero = {...a, id:3, orders:0, commission:0, views:70, cost:0};
const late = {...a, id:4, period:30, orders:42};
const pending = {...a, id:5, confirmed:0};
const DATA = {flow:{posts:[{...late, windows:[late,a]},b,zero,pending]}};
let accept = true;
const {radarPostPicker, valuePostPicker} = require("node:vm").runInNewContext(
  source.slice(start,end) + "\n({radarPostPicker,valuePostPicker})",
  {el, Option, DATA, confirm:()=>accept});
for (const [metric,field,want,other] of [
  ["orders","actual",8,"sample"],["margin","actual",45000,"sample"],
  ["profit","net",50000,null],["shares","views",200,"actions"]
]) {
  const vh = field==="actual";
  const keys = [field,"hours","cost",...(vh?["evidence"]:[]),...(other?[other]:[])];
  const elements = Object.fromEntries(keys.map(k=>[k,{value:""}]));
  elements[field].value = "17";
  const form = {elements};
  const box = vh ? valuePostPicker(form,metric,7) : radarPostPicker(form,7);
  const select = box.children[0].children[1];
  const pick = id => {select.value = String(id);select.onchange();};
  assert.deepEqual(select.children.map(o=>o.value),["","1","2","3"]);
  pick(1);
  assert.equal(elements[field].value,want);
  assert.equal(elements[field].readOnly,true);
  if(other){
    elements[other].value="100";
    accept=false;
    pick(2);
    assert.equal(select.value,"1");
    assert.equal(elements[other].value,"100");
    accept=true;
  }
  pick(2);
  assert.equal(elements[field].value,"");
  assert(select.error);
  assert.equal(elements.cost.value,1000);
  if(vh) assert(elements.evidence.value.endsWith("/B"));
  if(other) assert.equal(elements[other].value,"");
  pick(3);
  assert.equal(elements[field].value,metric==="shares"?70:0);
  assert.equal(select.error,"");
  pick("");
  assert.equal(elements[field].value,"17");
  assert.equal(elements[field].readOnly,false);
  assert.equal(elements.hours.value,"");
  if(vh) assert.equal(elements.evidence.value,"");
  console.log("PASS",metric);
}
