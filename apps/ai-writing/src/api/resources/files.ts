import type { FilesApi } from "../contracts/files.ts";
import { http } from "../transport.ts";

export const filesApi: FilesApi = {
  listFileVersions: (path) => http(`/fs/versions?path=${encodeURIComponent(path)}`),
  getFileVersion: (path,id) => http(`/fs/versions/${encodeURIComponent(id)}?path=${encodeURIComponent(path)}`),
  restoreFileVersion: (path,versionId,expectedHash) => http("/fs/restore",{method:"POST",body:JSON.stringify({path,versionId,expectedHash})}),
  listDirectoryMounts: () => http("/fs/mounts"),
  saveDirectoryMount: (input) => http("/fs/mounts",{method:"POST",body:JSON.stringify(input)}),
  removeDirectoryMount: (name) => http(`/fs/mounts/${encodeURIComponent(name)}`,{method:"DELETE"}),
  fsRead: (path) => http(`/fs/read?path=${encodeURIComponent(path)}`),
};
