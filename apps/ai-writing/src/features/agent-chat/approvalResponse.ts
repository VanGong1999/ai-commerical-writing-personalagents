import { toast } from "@xiezuomanju/ui";
import { approvalToast } from "./approvalState";

type Respond = (approve: boolean, editedArgs?: Record<string,unknown>, messageId?: string) => Promise<Record<string,unknown> | undefined>;

/** Shared author-facing result handling for each conversation entry. */
export function approvalResponder(respond: Respond, after?: () => void) {
  return async (approve: boolean, editedArgs?: Record<string,unknown>, messageId?: string) => {
    try {
      const result=await respond(approve,editedArgs,messageId);
      after?.();
      toast.info(approvalToast(result,approve));
    } catch (error) {
      toast.fail(`操作失败：${error instanceof Error ? error.message : String(error)}`);
    }
  };
}
