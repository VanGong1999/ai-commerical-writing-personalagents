import assert from 'node:assert/strict';
import test from 'node:test';
import { appendJobText, isJobReplayReset } from '../src/api/jobText.ts';

for (const options of [{ separator:'\n', maxChars:2000, includeMessage:true }, {maxChars:400}, {}]) {
  test('authoritative snapshot replaces old rendered partial without duplicating text '+JSON.stringify(options), () => {
    let text=appendJobText('', {type:'token',text:'旧的部分正文'}, options);
    text=appendJobText(text,{type:'replay_gap',reset:true,source:'durable_steps',message:'重建回放'},options);
    assert.equal(text,'');
    text=appendJobText(text,{type:'step',text:'已保存的完整正文'},options);
    text=appendJobText(text,{type:'done',status:'succeeded'},options);
    assert.equal(text,'已保存的完整正文');
  });
}

test('ordinary status and gap notifications cannot silently reset or duplicate text', () => {
  assert.equal(appendJobText('稿件',{type:'status',status:'running'}),'稿件');
  assert.equal(appendJobText('稿件',{type:'replay_gap',message:'提示'}),'稿件');
  assert.equal(isJobReplayReset({type:'token',reset:true}),false);
  assert.equal(appendJobText('上文',{type:'token',text:'后文'},{separator:'\n',maxChars:4}),'文\n后文');
});
