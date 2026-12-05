import test from 'node:test';
import assert from 'node:assert/strict';
import { approvalRequest, approvalNotice, approvalToast } from '../src/features/agent-chat/approvalState.ts';

test('approval binds the clicked card identity and rejects an unbound request', () => {
  assert.equal(approvalRequest(true,undefined,'older-card').messageId,'older-card');
  assert.equal(approvalRequest(false,undefined,'newer-card').messageId,'newer-card');
  assert.throws(()=>approvalRequest(true,undefined,undefined));
});
test('approval is not described as completed unless execution has completed', () => {
  assert.match(approvalToast({status:'completed',executed:true},true),/完成/);
  assert.match(approvalToast({status:'failed',approved:true,executed:false},true),/未完成/);
  assert.match(approvalToast({status:'uncertain',approved:true},true),/核对/);
  assert.match(approvalNotice([{type:'confirm_stale'}]).label,/失效/);
  assert.match(approvalNotice([{type:'confirm_executing'}]).label,/执行/);
  assert.match(approvalNotice([{type:'confirm_expired',historicalType:'confirm_completed'}]).label,/历史/);
});
test('pending card explains the proposal-time manual, timeout or veto choice', () => {
  assert.match(approvalNotice([{type:'confirm_required',confirmation:{decisionMode:'timeout',timeoutMinutes:3}}]).label,/3 分钟/);
  assert.match(approvalNotice([{type:'confirm_required',confirmation:{decisionMode:'manual'}}]).label,/手动/);
  assert.match(approvalNotice([{type:'confirm_required',confirmation:{decisionMode:'veto',vetoWindowMinutes:5}}]).label,/否决/);
});
test('revoking or replacing the current user choice removes an old automatic promise', () => {
  const actions=[{type:'confirm_required',confirmation:{decisionMode:'timeout',timeoutMinutes:3,approvalGrant:{grantId:'old-choice'}}}];
  assert.match(approvalNotice(actions,{mode:'manual',grantId:'new-choice'}).label,/停用/);
  assert.match(approvalNotice(actions,{mode:'timeout',grantId:'another-choice'}).label,/停用/);
  assert.match(approvalNotice(actions,{mode:'timeout',grantId:'old-choice'}).label,/3 分钟/);
});

test('editing approval rejects empty text instead of submitting original arguments', async () => {
  const {parseApprovalEdit}=await import('../src/features/agent-chat/approvalState.ts');
  assert.equal(typeof parseApprovalEdit,'function');
  for (const value of ['', '   ', 'null', '[]']) assert.throws(()=>parseApprovalEdit(value));
  assert.deepEqual(parseApprovalEdit('{"value":"new"}'),{value:'new'});
});
test('a submitted card stays blocked until authoritative messages replace it', async () => {
  const {markApprovalPendingRead}=await import('../src/features/agent-chat/approvalState.ts');
  assert.equal(typeof markApprovalPendingRead,'function');
  const messages=[{id:'clicked',actions:[{type:'confirm_required'}]},{id:'other'}];
  const pending=markApprovalPendingRead(messages,'clicked');
  assert.equal(pending[0].approvalNeedsRead,true);
  assert.equal(pending[1].approvalNeedsRead,undefined);
  assert.equal(messages[0].approvalNeedsRead,undefined);
});
