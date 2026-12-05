/** API response and input DTOs; no transport or view dependencies. */


export type FileVersion = {id:string;path:string;hash:string;createdAt:string};

export type DirectoryMount = {name:string;root:string;readOnly:boolean};
