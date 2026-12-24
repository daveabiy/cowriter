const test = require('node:test');
const assert = require('node:assert/strict');
const {definitions, valid} = require('../cowriter/explanation-experiments');
const close = (actual, expected, tolerance=1e-12) => assert.ok(Math.abs(actual-expected)<tolerance, `${actual} != ${expected}`);

test('scale anchor changes factors but preserves the product', () => {
  const {outputs,presets}=definitions.scale_gauge;
  for (const alpha of [.25,1,presets['Exact anchor']({u:2,M:1}),4]) {
    const values=outputs({alpha,r:.01,u:2});close(values['Transformed attenuation'],.02);
    close(values['Scaled mean'],2/alpha);close(values['Scaled ratio'],alpha*.01);
  }
});

test('CTF presets and signed coefficient changes satisfy the linear contrast invariant', () => {
  const spec=definitions.ctf_null;
  for (const Fr of [.001,.007,.01,.063,.1]) {
    const sample=name=>spec.sample(spec.presets[name]({Fr}),{Fr});
    close(sample('Phase zero')[0],0);close(sample('Attenuation zero')[1],0);
    close(sample('Equal transfer')[0],sample('Equal transfer')[1]);close(sample('DC')[1],1);
    for (const frequency of [0,.003,.05,.123,.5,...Object.values(spec.presets).map(preset=>preset({Fr}))]) {
      close(spec.outputs({Fr,f:frequency,r:.005,t:.03})['Contrast change'],0);
    }
  }
  const values=spec.outputs({Fr:.01,f:.05,r:.005,t:.01});
  close(values['Signed phase change (%)'],.7071067812,1e-8);close(values['Signed attenuation change (%)'],141.42135624,1e-8);
  assert.ok(!valid(spec,{Fr:0,f:.05,r:.005,t:.01}));
});

test('flat-field model retains negative values and flags singular relative outputs', () => {
  const {outputs}=definitions.flat_field;
  const values=outputs({epsilon_F:.01,A_true:.001,M:1});
  close(values['Artificial attenuation'],.00497516543,1e-10);close(values['Apparent attenuation'],.00597516543,1e-10);
  close(values['Relative error (%)'],497.51654266,1e-8);
  const singular=outputs({epsilon_F:-.5,A_true:0,M:0});assert.ok(singular['Apparent attenuation']<0);
  assert.equal(singular['Relative error (%)'],null);assert.equal(singular['Ratio bias'],null);
});