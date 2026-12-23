// Offline CLI boundary. Only ordinary source files and a NEW private output.
import {closeSync,constants as C,fstatSync,fsyncSync,linkSync,lstatSync,openSync,
  readSync,realpathSync,unlinkSync,writeFileSync} from 'node:fs';
import {randomUUID} from 'node:crypto';
import {basename,dirname,join} from 'node:path';
import {need} from '../engine-01-a-par-body/contract.mjs';
import {sha} from '../engine-01-a-upper-integration/profile.mjs';

function snapshot(fd,size,tag) {
  const raw=Buffer.alloc(size);
  for (let n=0;n<size;) {
    const count=readSync(fd,raw,n,size-n,n);
    need(count>0,tag+'-size');
    n+=count;
  }
  need(readSync(fd,Buffer.alloc(1),0,1,size)===0,tag+'-size');
  return raw;
}

export function readInput(path,size,tag) {
  const expected=lstatSync(path,{throwIfNoEntry:false});
  need(expected?.isFile(),tag+'-file');
  need(expected.size===size,tag+'-size');
  const fd=openSync(path,C.O_RDONLY|C.O_NOFOLLOW|C.O_NONBLOCK);
  try {
    const current=fstatSync(fd);
    need(current.isFile() && current.size===size && current.dev===expected.dev &&
      current.ino===expected.ino,tag+'-file');
    return snapshot(fd,size,tag);
  } finally {closeSync(fd);}
}

export function outputLocation(path) {
  const dir=realpathSync(dirname(path));
  for (let p=dir;;p=dirname(p)) {
    const git=join(p,'.git');
    // A managed workspace may have an empty reserved .git directory.
    need(basename(p)!=='.git' && !lstatSync(git,{throwIfNoEntry:false})?.isFile() &&
      !lstatSync(join(git,'HEAD'),{throwIfNoEntry:false}),'output-in-git');
    if (dirname(p)===p) break;
  }
  const file=join(dir,basename(path));
  need(!lstatSync(file,{throwIfNoEntry:false}),'output-exists');
  return file;
}

// Bind the final name only after a byte-for-byte readback. A racing creator
// wins instead of being overwritten. No rename-over-existing fallback.
export function writeNew(file,bytes,sha256) {
  need(sha(bytes)===sha256,'save-digest');
  const tmp=join(dirname(file),'.engine01-'+randomUUID()+'.tmp');
  const fd=openSync(tmp,'wx+',0o600);
  try {
    writeFileSync(fd,bytes);
    fsyncSync(fd);
    const check=snapshot(fd,bytes.length,'saved');
    need(check.equals(bytes) && sha(check)===sha256,'save-verify');
    linkSync(tmp,file);
  } finally {
    try {closeSync(fd);} finally {unlinkSync(tmp);}
  }
}
