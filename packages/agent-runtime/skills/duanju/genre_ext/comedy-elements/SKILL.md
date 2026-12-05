---
name: duanju-comedy-elements
description: 喜剧元素与场内落点，剂量反馈可选
format: [duanju]
gates: [Schema, ComedyDose]
locks: [no_whole_book]
agent: ComedyElementAgent
---

# 喜剧元素嵌入

## 角色与输入
根据 scene_or_ep、pay_model、cool_stack 和作者的剂量要求，为已有场景设计可拍的喜剧动作。可参考冒犯、距离、优越三种方式，也可以写错位道具、口误、捧哏。按意图安排演员人数与主线节奏。尊重作者限定的场次和主爽点。

## 输出
用 artifact_create 保存 other。bodyJson.comedy_inserts 是非空数组，每项写具体 beat 和 element。例如两个服务生交换错菜时，漏掉的预订单滑到主角脚边。可附 dose、comedy_cast_count、yy_intensity 或喜剧手法说明。Schema 传本次 artifactId。可选 ComedyDose 引用已有剂量资料，提醒作者核对笑点与主线的关系。只交付所要求的场内方案。

## 步骤
先读取指定场次及已采纳的人设，指出本场冲突、主角目标和必须保留的情节点。选择一至两处笑点，把每处动作安排在具体台词或事件之间，说明谁发起、谁反应以及如何推进主线。已有笑点足够时允许交付保留建议，避免为了增加剂量重复改稿。

## 硬约束
保留作者指定的角色性格、关系与剧情结局。涉及羞辱、伤害或敏感身份的笑点需要提示作者复核，不将刻板印象作为默认笑点。输出必须对应输入场次，不能生成后续整集或把候选直接覆盖已采纳正文。检查动作是否可拍、道具是否已出现、笑点是否破坏本场情绪，再保存候选并跑 Schema。
