"""Réorganisation explicite des seuls originaux gérés, identifiants immuables."""
from contextlib import contextmanager
import errno
import hashlib
import hmac
import json
import os
from pathlib import Path
import re
import stat
import unicodedata
from uuid import uuid4

from base_commune import Conflit
import gedon_coffre as coffre

MAX_PIECES = 600
MAX_OCTETS = 512 * 1024 * 1024
ARCHIVE = ".sauvegardes-reorganisation-gedon"
ORIGINAUX = "originaux-solution-plus"
FLAGS = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW


def _json(value):
    return json.dumps(value,ensure_ascii=False,sort_keys=True,separators=(",",":"))


def _hash(value):
    return hashlib.sha256(_json(value).encode("utf-8")).hexdigest()


def _segment(text):
    if (not isinstance(text,str) or not text or len(text)>80 or text in (".","..") or
            re.search(r"[\\/\x00-\x1f\x7f]",text)):
        raise ValueError("Un sous-dossier GED&ON est invalide.")
    return text


def _nom_fichier(nom,version,extension):
    if (not isinstance(nom,str) or not 1<=len(nom.encode("utf-8"))<=255 or
            nom in (".","..") or not coffre._nom_stocke_valide(nom,version,extension) or
            re.search(r"[\\/:\x00-\x1f\x7f]",nom)):
        raise ValueError("Un nom de fichier GED&ON n’est pas sûr.")
    return nom


def _racine(store,mode,raw,existing):
    solution=coffre._racine_sol(store)
    if mode=="solution":
        if existing and raw!=str(solution):
            raise ValueError("Une ancienne racine interne ne correspond plus au serveur local.")
        return solution
    if mode!="gedon" or not isinstance(raw,str) or len(raw)>1000 or re.search(r"[\x00-\x1f\x7f]",raw):
        raise ValueError("Chemin de dossier GED&ON invalide.")
    try:
        path=Path(raw.strip()).expanduser()
        if not path.is_absolute():
            raise ValueError
        canonical=path.resolve(strict=True)
        if canonical!=path or not canonical.is_dir():
            raise ValueError
        home=Path.home().resolve()
        data=Path(store.path).resolve().parent
        mounts=Path("/Volumes")
        allowed=((canonical!=home and canonical.is_relative_to(home))
                or (canonical!=data and canonical.is_relative_to(data))
                or (canonical.is_relative_to(mounts) and len(canonical.parts)>=4))
        if not allowed:
            raise ValueError
        return canonical
    except (ValueError,OSError,RuntimeError):
        raise ValueError("Choisissez une racine GED&ON existante, locale ou sur un volume monté, sans raccourci ni lien symbolique.") from None


@contextmanager
def _dossier(root,parts,create=False,solution=False):
    """Descendre avec des descripteurs sans jamais suivre un lien de répertoire."""
    fd=os.open(root.anchor,FLAGS)
    try:
        path=(*root.parts[1:],*parts)
        for i,part in enumerate(path):
            can_create=create and (i>=len(root.parts)-1 or (solution and i==len(root.parts)-2))
            if can_create:
                try:
                    os.mkdir(part,0o700,dir_fd=fd)
                except FileExistsError:
                    pass
                else:
                    os.fsync(fd)
            child=os.open(part,FLAGS,dir_fd=fd)
            os.close(fd)
            fd=child
        yield fd
    finally:
        os.close(fd)


def _identity(st):
    return [st.st_dev,st.st_ino,st.st_size,st.st_mtime_ns]


def _signature(fd,filename,taille,version,garder=False):
    # O_NONBLOCK évite de s’arrêter sur un FIFO créé hors du logiciel.
    with os.fdopen(os.open(filename,os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK,dir_fd=fd),"rb") as file:
        st=os.fstat(file.fileno())
        if not stat.S_ISREG(st.st_mode) or st.st_size!=taille or not 0<taille<=coffre.MAX_FILE:
            raise ValueError("Le fichier n’est pas régulier ou sa taille ne correspond pas à la fiche.")
        raw=file.read(taille+1)
        if len(raw)!=taille or hashlib.sha256(raw).hexdigest()!=version or _identity(st)!=_identity(os.fstat(file.fileno())):
            raise ValueError("Les octets ont changé ou ne correspondent pas à leur empreinte.")
        return _identity(st),raw if garder else None


def _identite_dir(root,parts=()):
    try:
        with _dossier(root,parts) as fd:
            st=os.fstat(fd)
            return [st.st_dev,st.st_ino]
    except FileNotFoundError:
        return None


def _reglages(db,store,dossier,payload):
    if not isinstance(payload,dict) or type(payload.get("revision")) is not int:
        raise ValueError("La révision des paramètres GED&ON est obligatoire.")
    row=store._lire(db,dossier,"gedon-parametres","")
    rev,old=(row[0],json.loads(row[1])) if row else (0,{})
    if payload["revision"]!=rev:
        raise Conflit("Les paramètres GED&ON ont changé. Recalculez l’aperçu.")
    mode=payload.get("mode")
    root=_racine(store,mode,payload.get("racine",""),False)
    levels=coffre._niveaux(payload.get("arborescence",old.get("arborescence",[])))
    nommage=coffre.normaliser_nommage(payload.get("nommage",old.get("nommage",[])))
    docs=payload.get("documents_solution",old.get("documents_solution","reference"))
    if docs not in ("reference","copie"):
        raise ValueError("Choisissez la présentation des documents de Solution Plus.")
    moved=payload.get("reorganiser_existant",True)
    if type(moved) is not bool:
        raise ValueError("Choisissez si les originaux existants doivent être réorganisés.")
    oldmode=old.get("mode","solution")
    oldroot=str(coffre._racine_sol(store)) if oldmode=="solution" else old.get("racine","")
    new={**old,"mode":mode,"racine":str(root) if mode=="gedon" else old.get("racine",""),
         "arborescence":levels,"nommage":nommage,"documents_solution":docs}
    ancien={"mode":oldmode,"racine_active":oldroot,"arborescence":old.get("arborescence",[]),
            "documents_solution":old.get("documents_solution","reference"),"nommage":old.get("nommage",[])}
    nouveau={"mode":mode,"racine_active":str(root),"arborescence":levels,"nommage":nommage,"documents_solution":docs}
    if not moved and {k:v for k,v in ancien.items() if k!="documents_solution"}!={
            k:v for k,v in nouveau.items() if k!="documents_solution"}:
        raise ValueError("Un changement de racine, d’arborescence ou de nommage doit réorganiser les originaux après aperçu.")
    return old,new,ancien,nouveau,root,moved


def _inventaire(db,dossier):
    if not coffre._existe(db):
        return []
    base="""SELECT original.version,original.nom,original.nature,original.depose_le,
        original.taille,original.racine,original.stockage,original.format,"""
    if coffre._stock_classement(db):
        sql=base+"""classement.revision,classement.contenu,classement.chemin,classement.remplace
            FROM gedon_originaux AS original LEFT JOIN gedon_classement AS classement
             ON original.dossier=classement.dossier AND original.version=classement.version"""
    else:
        sql=base+"NULL,NULL,NULL,NULL FROM gedon_originaux AS original"
    return db.execute(sql+" WHERE original.dossier=? ORDER BY original.version LIMIT ?",
                      (dossier,MAX_PIECES+1)).fetchall()


def _plan(db,store,dossier,payload):
    if not isinstance(dossier,str) or not re.fullmatch(r"[a-f0-9]{32}",dossier):
        raise ValueError("Dossier GED&ON invalide.")
    old,new,ancien,nouveau,target,moved=_reglages(db,store,dossier,payload)
    rows=_inventaire(db,dossier) if moved else []
    if len(rows)>MAX_PIECES or sum(row[4] for row in rows)>MAX_OCTETS:
        raise ValueError("La réorganisation groupée est limitée à 600 originaux et 512 Mo par dossier.")
    observations=[]
    documents=[]
    blockers=[]
    prepared=[]
    destinations=set()
    dest_root_id=_identite_dir(target)
    prefix=(ORIGINAUX,dossier)
    for row in rows:
        ident,nom,nature,day,taille,racine,stock,ext,rev,content,oldpath,remplace=row
        before=after=None
        entry={"id":ident,"nom":nom,"ancien":"","nouveau":"","etat":"bloque"}
        try:
            coffre._version(ident)
            if ext not in coffre.FORMATS:
                raise ValueError("Extension d’original inconnue.")
            previous_name=_nom_fichier(coffre.fichier_stocke(db,dossier,ident,ext),ident,ext)
            source=_racine(store,stock,racine,True)
            segments=json.loads(oldpath) if oldpath is not None else []
            if not isinstance(segments,list) or len(segments)>6:
                raise ValueError("Arborescence d’origine invalide.")
            current=tuple(_segment(p) for p in segments)
            fields=coffre._classement(json.loads(content) if content is not None else {})
            wanted=tuple(_segment(p) for p in coffre._rangement(new["arborescence"],fields,nature,day))
            nommage={**fields,"titre":fields["titre"] or Path(nom).stem,
                     "date_document":fields["date_document"] or day[:10],
                     "categorie":fields["categorie"] or coffre.NATURES.get(nature,nature)}
            filename=_nom_fichier(coffre.nom_stocke(ident,ext,nommage,new["nommage"]),ident,ext)
            olddir=prefix+current
            newdir=prefix+wanted
            entry.update(ancien=str(source.joinpath(*olddir,previous_name)),nouveau=str(target.joinpath(*newdir,filename)))
            cle=unicodedata.normalize("NFD",entry["nouveau"]).casefold()
            if cle in destinations:
                raise ValueError("Plusieurs originaux auraient le même nom final. Modifiez la règle avant de réorganiser.")
            destinations.add(cle)
            with _dossier(source,olddir) as fd:
                before,_=_signature(fd,previous_name,taille,ident)
                st=os.fstat(fd)
                source_dir=[st.st_dev,st.st_ino]
            try:
                with _dossier(target,newdir) as fd:
                    st=os.fstat(fd)
                    target_dir=[st.st_dev,st.st_ino]
                    try:
                        after,_=_signature(fd,filename,taille,ident)
                    except ValueError as exc:
                        raise ValueError("Un fichier incompatible occupe le nom de destination. Aucun remplacement n’est permis.") from exc
            except FileNotFoundError:
                after=None
            same=(entry["ancien"]==entry["nouveau"] or (after is not None and
                     source_dir==target_dir and before[:2]==after[:2]))
            if same and after is None:
                raise ValueError("L’original ne peut pas être retrouvé à son emplacement.")
            entry["etat"]="inchange" if same else "reutilise" if after is not None else "a_deplacer"
            prepared.append((row,source,olddir,newdir,wanted,previous_name,filename,before,after,same))
        except (ValueError,OSError,TypeError) as error:
            reason=("Un dossier ou un fichier manque ou n’est pas accessible sans suivre de lien." if isinstance(error,OSError)
                    else str(error))
            blockers.append({"id":ident,"nom":nom,"motif":reason})
        observations.append((row,entry["ancien"],entry["nouveau"],before,after,entry["etat"]))
        documents.append(entry)
    count=sum(not p[-1] for p in prepared)
    token=_hash((dossier,payload["revision"],old,new,moved,dest_root_id,observations,blockers))
    preview={"revision":payload["revision"],"token":token,"ancien":ancien,"nouveau":nouveau,"total":len(rows),
             "a_deplacer":count,"identiques":len(prepared)-count,
             "octets":sum(p[0][4] for p in prepared if not p[-1]),
             "documents":documents,"blocages":blockers,"applicable":not blockers}
    return preview,new,target,prepared


def previsualiser(store,dossier,payload):
    with store.connexion() as db:
        db.execute("BEGIN")
        return _plan(db,store,dossier,payload)[0]


def _copier(fd,filename,raw,ident):
    temp=".copie-"+uuid4().hex
    try:
        with os.fdopen(os.open(temp,os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW | os.O_WRONLY,0o600,dir_fd=fd),"wb") as stream:
            stream.write(raw);stream.flush();os.fsync(stream.fileno())
        try:
            os.link(temp,filename,src_dir_fd=fd,dst_dir_fd=fd,follow_symlinks=False)
        except FileExistsError:
            raise Conflit("Un fichier est apparu à la destination. Recalculez l’aperçu.") from None
        return _identity(os.stat(filename,dir_fd=fd,follow_symlinks=False))
    finally:
        try:
            os.unlink(temp,dir_fd=fd)
        except FileNotFoundError:
            pass


def _enlever_si_identique(fd,filename,previous):
    try:
        current=os.stat(filename,dir_fd=fd,follow_symlinks=False)
    except FileNotFoundError:
        return False
    if not stat.S_ISREG(current.st_mode) or _identity(current)!=previous:
        return False
    os.unlink(filename,dir_fd=fd)
    os.fsync(fd)
    return True


def _retablir(copies,target,solution):
    for parts,filename,previous in reversed(copies):
        try:
            with _dossier(target,parts,solution=solution) as fd:
                _enlever_si_identique(fd,filename,previous)
        except OSError:
            # L’ancienne base reste intégralement lisible même si un volume
            # déconnecté conserve une copie préparatoire devenue orpheline.
            pass


def _ancrer_sql(db,store,dossier,revision,config,plan,target):
    if plan:
        db.execute(coffre.CLASSEMENT)
        db.execute(coffre.STOCKAGE_FICHIERS)
    for row,source,olddir,newdir,wanted,previous_name,filename,before,after,same in plan:
        ident,nom,nature,day,taille,racine,stock,ext,rev,content,oldpath,remplace=row
        root=str(target)
        path=_json(wanted)
        if racine!=root or stock!=config["mode"]:
            db.execute("UPDATE gedon_originaux SET racine=?,stockage=? WHERE dossier=? AND version=?",
                       (root,config["mode"],dossier,ident))
        renamed=filename!=previous_name
        if renamed:
            if filename==ident+ext:
                db.execute("DELETE FROM gedon_fichiers_stockes WHERE dossier=? AND version=?",(dossier,ident))
            else:
                db.execute("""INSERT INTO gedon_fichiers_stockes(dossier,version,fichier) VALUES (?,?,?)
                              ON CONFLICT(dossier,version) DO UPDATE SET fichier=excluded.fichier""",
                           (dossier,ident,filename))
        changed=oldpath is not None and (tuple(json.loads(oldpath))!=wanted or renamed or racine!=root)
        if changed or (oldpath is None and wanted):
            if rev is None:
                db.execute("INSERT INTO gedon_classement(dossier,version,revision,contenu,chemin,remplace) VALUES (?,?,1,?,?,NULL)",
                           (dossier,ident,_json(coffre._classement({})),path))
            else:
                db.execute("UPDATE gedon_classement SET revision=revision+1,chemin=? WHERE dossier=? AND version=?",
                           (path,dossier,ident))
    return store._ecrire(db,dossier,"gedon-parametres","",revision,config)


def _retirer_dossiers_vides(candidats,proteges):
    """Retrait non récursif, uniquement de sous-dossiers connus et devenus vides."""
    retires,conserves=[],[]
    for (root,parts),attendu in sorted(candidats.items(),
          key=lambda row:(-len(row[0][1]),str(row[0][0].joinpath(*row[0][1])))):
        if len(parts)<2 or (root,parts) in proteges or attendu is None:
            continue
        path=str(root.joinpath(*parts))
        try:
            with _dossier(root,parts[:-1]) as parent:
                st=os.stat(parts[-1],dir_fd=parent,follow_symlinks=False)
                if not stat.S_ISDIR(st.st_mode) or [st.st_dev,st.st_ino]!=attendu:
                    conserves.append({"chemin":path,"motif":"Le sous-dossier a changé ; il est conservé."})
                    continue
                try:
                    os.rmdir(parts[-1],dir_fd=parent)
                except OSError as error:
                    if error.errno in (errno.ENOTEMPTY,errno.EEXIST):
                        if len(parts)>2:
                            conserves.append({"chemin":path,"motif":"Le sous-dossier n’est pas vide."})
                        continue
                    raise
                retires.append(path)
        except FileNotFoundError:
            pass
        except OSError:
            conserves.append({"chemin":path,"motif":"Le sous-dossier n’a pas pu être retiré."})
    return retires,conserves


def _archiver(store,dossier,plan,target,config,tag,revision):
    count=0
    retained=[]
    folders=set()
    candidats={}
    proteges={(target,ligne[3][:i]) for ligne in plan for i in range(2,len(ligne[3])+1)}
    # Une migration plus récente ne doit pas voir son emplacement effacé.
    with store.connexion() as db:
        db.execute("BEGIN IMMEDIATE")
        row=store._lire(db,dossier,"gedon-parametres","")
        active=bool(row and row[0]==revision)
        for row,source,olddir,newdir,wanted,previous_name,filename,before,after,same in plan:
            if same:
                continue
            ident,nom,_,_,taille,*_=row
            try:
                if not active:
                    raise ValueError("De nouveaux paramètres ont été enregistrés ; l’ancienne copie reste conservée.")
                with _dossier(target,newdir) as fd:
                    _signature(fd,filename,taille,ident)
                # Rejouer aussi la lecture officielle avec le nouvel index réellement commis.
                info,raw=coffre.chercher(store,dossier,ident,original=True)
                if info.get("id")!=ident or hashlib.sha256(raw).hexdigest()!=ident:
                    raise ValueError("La lecture native du nouvel original ne peut pas être vérifiée.")
                parents={}
                for depth in range(2,len(olddir)+1):
                    parts=olddir[:depth]
                    try:
                        parents[source,parts]=_identite_dir(source,parts)
                    except OSError:
                        pass
                with _dossier(source,olddir) as orig:
                    actual,_=_signature(orig,previous_name,taille,ident)
                    if actual!=before:
                        raise ValueError("L’emplacement d’origine a changé ; aucune suppression n’a été effectuée.")
                    parts=(ARCHIVE,dossier,tag,*olddir[2:])
                    with _dossier(source,parts,create=True) as arch:
                        try:
                            os.link(previous_name,previous_name,src_dir_fd=orig,dst_dir_fd=arch,follow_symlinks=False)
                        except FileExistsError:
                            pass  # Réutiliser seulement après une relecture vérifiée.
                        _signature(arch,previous_name,taille,ident)
                        os.fsync(arch)
                        if not _enlever_si_identique(orig,previous_name,before):
                            raise ValueError("L’original n’a pas pu être retiré de son ancien emplacement.")
                    folders.add(str(source.joinpath(*parts[:3])))
                candidats.update(parents)
                count+=1
            except (OSError,ValueError) as error:
                retained.append({"id":ident,"nom":nom,"motif":str(error) if isinstance(error,ValueError)
                                 else "Ancien exemplaire non archivé automatiquement ; il reste à vérifier."})
        retires,conserves=_retirer_dossiers_vides(candidats,proteges) if active else ([],[])
    return count,retained,sorted(folders),retires,conserves


def appliquer(store,dossier,payload):
    if not isinstance(payload,dict) or payload.get("confirmer") is not True:
        raise ValueError("Confirmez l’aperçu avant de réorganiser les originaux.")
    token=payload.get("token")
    if not isinstance(token,str) or not re.fullmatch(r"[a-f0-9]{64}",token):
        raise ValueError("Aperçu de réorganisation manquant ou invalide.")
    copies=[]
    try:
        with store.connexion() as db:
            db.execute("BEGIN IMMEDIATE")
            preview,config,target,plan=_plan(db,store,dossier,payload)
            if not hmac.compare_digest(token,preview["token"]):
                raise Conflit("L’inventaire, les paramètres ou un emplacement ont changé. Recalculez l’aperçu.")
            if not preview["applicable"]:
                raise ValueError("Résolvez les blocages de l’aperçu avant d’enregistrer.")
            internal=config["mode"]=="solution"
            try:
                for row,source,olddir,newdir,wanted,previous_name,filename,before,after,same in plan:
                    if same:
                        continue
                    ident,nom,_,_,taille,*_=row
                    with _dossier(source,olddir) as source_fd:
                        actual,raw=_signature(source_fd,previous_name,taille,ident,garder=True)
                        if actual!=before:
                            raise Conflit("Un original a changé depuis l’aperçu. Recommencez.")
                    with _dossier(target,newdir,create=True,solution=internal) as target_fd:
                        if after is not None:
                            current,_=_signature(target_fd,filename,taille,ident)
                            if current!=after:
                                raise Conflit("Une destination a changé. Recalculez l’aperçu.")
                        else:
                            signature=_copier(target_fd,filename,raw,ident)
                            copies.append((newdir,filename,signature))
                            os.fsync(target_fd)
                            _signature(target_fd,filename,taille,ident)
                        # Valider la destination avec le lecteur natif AVANT l’index.
                        coffre._octets(target.joinpath(*newdir),filename,taille,ident)
                revision=_ancrer_sql(db,store,dossier,payload["revision"],config,plan,target)
            except BaseException:
                _retablir(copies,target,internal)
                raise
    except OSError as error:
        raise ValueError("La réorganisation n’a pas été enregistrée. Vérifiez l’accès aux dossiers et l’espace disponible.") from error
    try:
        archives,retenus,chemins,dossiers_retires,dossiers_conserves=_archiver(store,dossier,plan,target,config,token[:20],revision)
    except Exception:
        archives=0
        retenus=[{"id":item["id"],"nom":item["nom"],"motif":"Archivage non confirmé ; aucune suppression supplémentaire n’a été tentée."}
                 for item in preview["documents"] if item["etat"]!="inchange"]
        chemins=[]
        dossiers_retires,dossiers_conserves=[],[]
    message="Paramètres GED&ON enregistrés après vérification des originaux."
    if dossiers_retires:
        message+=f" {len(dossiers_retires)} ancien(s) sous-dossier(s) vide(s) supprimé(s)."
    if dossiers_conserves:
        message+=f" {len(dossiers_conserves)} sous-dossier(s) conservé(s)."
    return {"message":message,"parametres":coffre.parametres(store,dossier),"total":preview["total"],
            "deplaces":preview["a_deplacer"],"archives":archives,"retenus":retenus,"sauvegarde":chemins,
            "dossiers_vides_supprimes":dossiers_retires,"dossiers_conserves":dossiers_conserves}
