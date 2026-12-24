// Offline CLI boundary. Only ordinary source files and a NEW private output.
import fs,{closeSync,constants as C,fstatSync,lstatSync,openSync,readSync} from 'node:fs';
import {createHash,randomUUID} from 'node:crypto';
import {basename,dirname,join,parse,resolve} from 'node:path';
import {need} from '../engine-01-a-par-body/contract.mjs';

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

const sha=bytes=>createHash('sha256').update(bytes).digest('hex');
const big={bigint:true};
const same=(a,b)=>a.dev===b.dev && a.ino===b.ino;
const outputs=new WeakMap();

// Linux, trusted stable hierarchy only. Node's pathname operations are not
// descriptor-relative. Keep the selected directory open across the whole build.
function inspect(file) {
  const dir=dirname(file);
  need(file===resolve(file) && fs.realpathSync(dir)===dir,'output-path');
  const user=BigInt(process.geteuid()),system=fs.lstatSync(parse(dir).root,big).uid;
  for (let p=dir;;p=dirname(p)) {
    const git=join(p,'.git'),entry=fs.lstatSync(git,{throwIfNoEntry:false});
    // A managed workspace may have an empty reserved .git directory.
    need(basename(p)!=='.git' && (!entry || (entry.isDirectory() &&
      !fs.lstatSync(join(git,'HEAD'),{throwIfNoEntry:false}))),'output-in-git');
    if (p!==dir) {
      const s=fs.lstatSync(p,big),systemOwner=s.uid===0n || s.uid===system;
      // The system temporary directory may be sticky. The leaf must be private.
      need(s.isDirectory() && (s.uid===user || systemOwner) &&
        ((s.mode&0o022n)===0n || (systemOwner && (s.mode&0o1000n)!==0n)),'output-parent');
    }
    if (dirname(p)===p) break;
  }
  const info=fs.lstatSync(dir,big);
  need(info.isDirectory() && info.uid===user && (info.mode&0o7777n)===0o700n,'output-private');
  if (fs.lstatSync(file,{throwIfNoEntry:false}))
    throw Object.assign(Error('output-exists'),{code:'EEXIST'});
  return info;
}

export function outputLocation(file) {
  const expected=inspect(file);
  const fd=fs.openSync(dirname(file),C.O_RDONLY|C.O_DIRECTORY|C.O_NOFOLLOW);
  try {
    need(same(expected,fstatSync(fd,big)),'output-directory-changed');
    const handle=Object.freeze({close() { if (outputs.delete(handle)) closeSync(fd); }});
    outputs.set(handle,{fd,file});
    return handle;
  } catch (error) {
    closeSync(fd);
    throw error;
  }
}

function recheck(handle) {
  need(outputs.has(handle),'output-closed');
  const {fd,file}=outputs.get(handle);
  need(same(inspect(file),fstatSync(fd,big)),'output-directory-changed');
  return file;
}

// Verify the bytes before publishing. Only an exclusive link can create the final name.
export function writeNew(handle,bytes,sha256) {
  need(sha(bytes)===sha256,'save-digest');
  const file=recheck(handle);
  const tmp=join(dirname(file),'.engine01-'+randomUUID()+'.tmp');
  const fd=fs.openSync(tmp,'wx+',0o600);
  try {
    const created=fstatSync(fd,big);
    need(created.isFile() && created.uid===BigInt(process.geteuid()) &&
      (created.mode&0o7777n)===0o600n,'save-private');
    recheck(handle);
    fs.writeFileSync(fd,bytes);
    fs.fsyncSync(fd);
    const check=snapshot(fd,bytes.length,'saved');
    need(check.equals(bytes) && sha(check)===sha256,'save-verify');
    const named=fs.lstatSync(tmp,big);
    need(same(created,named) && named.mode===created.mode && named.uid===created.uid,'save-identity');
    recheck(handle);
    fs.linkSync(tmp,file);
  } finally {
    try {
      const entry=fs.lstatSync(tmp,{...big,throwIfNoEntry:false});
      if (entry && same(entry,fstatSync(fd,big))) fs.unlinkSync(tmp);
    } finally {closeSync(fd);}
  }
}
