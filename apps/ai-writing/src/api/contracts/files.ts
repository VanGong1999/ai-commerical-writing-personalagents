import type { DirectoryMount, FileVersion } from "../types/files.ts";

export type FilesApi = {
  listFileVersions: (path:string) => Promise<{versions:FileVersion[]}>;
  getFileVersion: (path:string,versionId:string) => Promise<{content:string;hash:string}>;
  restoreFileVersion: (path:string,versionId:string,expectedHash:string) => Promise<{hash:string}>;
  listDirectoryMounts: () => Promise<{mounts:DirectoryMount[]}>;
  saveDirectoryMount: (input:DirectoryMount) => Promise<DirectoryMount>;
  removeDirectoryMount: (name:string) => Promise<{status:string}>;
  fsRead: (path:string) => Promise<{raw:string;hash?:string;readOnly?:boolean}>;
};
