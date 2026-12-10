from pathlib import Path
import tempfile, os, sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import solution_plus as app
from livre_comptable import creer_livre, ouvrir_livre

with tempfile.TemporaryDirectory() as tmp:
    root=Path(tmp); os.environ["GESTION_PLUS_DATA"]=str(root/"gestion")
    with app.Server(("127.0.0.1",0),root/"data") as server:
        for automatique in (False,True):
            key=server.ajouter("Reprise fictive" if automatique else "Cloture fictive")
            d=server.ouvrir(key)
            service=app.Services(d)
            files={}
            ref=creer_livre(files,key,d.company,service.bilan(),"simplifie")
            book=ouvrir_livre(files,ref)
            for code,label in (("218300","Matériel"),("101000","Capital"),("606300","Fournitures")):
                if code not in book.table("comptes"): book.ajouter_compte(code,label,"test")
            if automatique:
                exo,start,_,_=book.rows("exercices")[0]
                book.insert("ecritures",[("E-AN","AN"+exo+"-0001","AN",exo,start,start,start,start,"À-nouveaux","AN","validee",
                    "cloture","ouverture","","","",0,"","","",start,"Recette","","fictif")])
                book.insert("lignes",[("L1","E-AN",1,"218300","","Matériel",12000,0,"aucune",0,0,"",""),
                                      ("L2","E-AN",2,"101000","","Capital",0,12000,"aucune",0,0,"","")])
            book.save()
            server.store.ecrire(key,"compta","",0,{"format":"compta-plus/1","dossiers":list(files.items())})
        print(f"http://127.0.0.1:{server.server_port}/",flush=True)
        server.serve_forever()
