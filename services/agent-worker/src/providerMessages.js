// Match AgentChatMessageIn. Compaction annotations belong to the durable
// working journal; their rendered evidence is already present in content.
const fields = ['role','content','name','tool_call_id','tool_calls','reasoning_content','reasoning_details'];
export function providerMessages(messages) {
  return messages.map(message=>Object.fromEntries(fields.filter(key=>Object.hasOwn(message,key)).map(key=>[key,message[key]])));
}
