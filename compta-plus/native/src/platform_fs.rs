use std::path::Path;

#[cfg(not(target_arch = "wasm32"))]
pub use std::fs::*;

#[cfg(not(target_arch = "wasm32"))]
pub use std::env::temp_dir;

pub trait VirtualPath {
    fn file_exists(&self) -> bool;
    fn file_is_dir(&self) -> bool;
    fn file_is_file(&self) -> bool;
}

impl VirtualPath for Path {
    fn file_exists(&self) -> bool { metadata(self).is_ok() }
    fn file_is_dir(&self) -> bool { metadata(self).is_ok_and(|info| info.is_dir()) }
    fn file_is_file(&self) -> bool { metadata(self).is_ok_and(|info| info.is_file()) }
}

#[cfg(target_arch = "wasm32")]
pub use web::*;

#[cfg(target_arch = "wasm32")]
mod web {
    use super::VirtualPath;
    use std::{cell::{Cell, RefCell}, collections::{BTreeMap, BTreeSet}, ffi::OsString,
        io::{self, Cursor, ErrorKind, Read, Write}, path::{Component, Path, PathBuf}};
    use js_sys::{Array, Uint8Array};
    use wasm_bindgen::{JsCast, JsValue};

    thread_local! {
        static FILES: RefCell<BTreeMap<PathBuf, Option<Vec<u8>>>> = RefCell::new(BTreeMap::new());
        static CHANGES: RefCell<BTreeSet<PathBuf>> = RefCell::new(BTreeSet::new());
        static DIRTY: Cell<bool> = const { Cell::new(false) };
    }

    fn normalize(path: &Path) -> PathBuf {
        let mut clean = PathBuf::from("/");
        for part in path.components() {
            match part {
                Component::Normal(name) => clean.push(name),
                Component::ParentDir => { clean.pop(); }
                _ => {}
            }
        }
        clean
    }

    fn missing() -> io::Error { ErrorKind::NotFound.into() }

    fn mark_changed(path: PathBuf) {
        CHANGES.with_borrow_mut(|changes| changes.insert(path));
        DIRTY.set(true);
    }

    pub fn temp_dir() -> PathBuf { PathBuf::from("/tmp") }

    pub struct File {
        writer: Option<PathBuf>,
        bytes: Cursor<Vec<u8>>,
    }

    impl File {
        pub fn open(path: impl AsRef<Path>) -> io::Result<Self> {
            Ok(Self { writer: None, bytes: Cursor::new(read(path)?) })
        }

        pub fn create(path: impl AsRef<Path>) -> io::Result<Self> {
            let path = normalize(path.as_ref());
            write(&path, [])?;
            Ok(Self { writer: Some(path), bytes: Cursor::new(Vec::new()) })
        }

        pub fn sync_all(&self) -> io::Result<()> {
            match &self.writer {
                Some(path) => write(path, self.bytes.get_ref()),
                None => Ok(()),
            }
        }
    }

    impl Read for File {
        fn read(&mut self, data: &mut [u8]) -> io::Result<usize> { self.bytes.read(data) }
    }

    impl Write for File {
        fn write(&mut self, data: &[u8]) -> io::Result<usize> { self.bytes.write(data) }
        fn flush(&mut self) -> io::Result<()> { self.sync_all() }
    }

    #[derive(Clone, Copy)]
    pub struct Metadata { file: bool, len: u64 }
    impl Metadata {
        pub fn is_dir(self) -> bool { !self.file }
        pub fn is_file(self) -> bool { self.file }
        pub fn len(self) -> u64 { self.len }
    }

    pub struct FileType(Metadata);
    impl FileType {
        pub fn is_dir(&self) -> bool { self.0.is_dir() }
        pub fn is_file(&self) -> bool { self.0.is_file() }
        pub fn is_symlink(&self) -> bool { false }
    }

    pub struct Entry(PathBuf, Metadata);
    impl Entry {
        pub fn path(&self) -> PathBuf { self.0.clone() }
        pub fn file_name(&self) -> OsString { self.0.file_name().unwrap_or_default().into() }
        pub fn metadata(&self) -> io::Result<Metadata> { Ok(self.1) }
        pub fn file_type(&self) -> io::Result<FileType> { Ok(FileType(self.1)) }
    }

    fn info(data: &Option<Vec<u8>>) -> Metadata {
        Metadata { file: data.is_some(), len: data.as_ref().map_or(0, |bytes| bytes.len() as u64) }
    }

    pub fn metadata(path: impl AsRef<Path>) -> io::Result<Metadata> {
        FILES.with_borrow(|files| files.get(&normalize(path.as_ref())).map(info).ok_or_else(missing))
    }

    pub fn create_dir_all(path: impl AsRef<Path>) -> io::Result<()> {
        let path = normalize(path.as_ref());
        FILES.with_borrow_mut(|files| {
            for dir in path.ancestors() {
                if files.get(dir).is_some_and(Option::is_some) { return Err(ErrorKind::NotADirectory.into()); }
            }
            for dir in path.ancestors() { files.entry(dir.to_owned()).or_insert(None); }
            Ok(())
        })
    }

    pub fn read(path: impl AsRef<Path>) -> io::Result<Vec<u8>> {
        FILES.with_borrow(|files| files.get(&normalize(path.as_ref())).and_then(Clone::clone).ok_or_else(missing))
    }

    pub fn read_to_string(path: impl AsRef<Path>) -> io::Result<String> {
        String::from_utf8(read(path)?).map_err(|error| io::Error::new(ErrorKind::InvalidData, error))
    }

    pub fn write(path: impl AsRef<Path>, data: impl AsRef<[u8]>) -> io::Result<()> {
        let path = normalize(path.as_ref());
        if !path.parent().is_some_and(|parent| parent.file_is_dir()) { return Err(missing()); }
        if path.file_is_dir() { return Err(ErrorKind::IsADirectory.into()); }
        FILES.with_borrow_mut(|files| files.insert(path.clone(), Some(data.as_ref().to_vec())));
        mark_changed(path);
        Ok(())
    }

    pub fn rename(from: impl AsRef<Path>, to: impl AsRef<Path>) -> io::Result<()> {
        let from = normalize(from.as_ref());
        let to = normalize(to.as_ref());
        if !to.parent().is_some_and(|parent| parent.file_is_dir()) { return Err(missing()); }
        if to.file_is_dir() { return Err(ErrorKind::IsADirectory.into()); }
        FILES.with_borrow_mut(|files| {
            let data = files.remove(&from).ok_or_else(missing)?;
            files.insert(to.clone(), data);
            Ok::<_, io::Error>(())
        })?;
        mark_changed(from);
        mark_changed(to);
        Ok(())
    }

    pub fn copy(from: impl AsRef<Path>, to: impl AsRef<Path>) -> io::Result<u64> {
        let data = read(from)?;
        write(to, &data)?;
        Ok(data.len() as u64)
    }

    pub fn remove_file(path: impl AsRef<Path>) -> io::Result<()> {
        let path = normalize(path.as_ref());
        if !path.file_is_file() { return Err(missing()); }
        FILES.with_borrow_mut(|files| files.remove(&path));
        mark_changed(path);
        Ok(())
    }

    pub fn remove_dir_all(path: impl AsRef<Path>) -> io::Result<()> {
        let path = normalize(path.as_ref());
        FILES.with_borrow_mut(|files| files.retain(|entry, data| {
            let remove = entry.starts_with(&path);
            if remove && data.is_some() { mark_changed(entry.clone()); }
            !remove
        }));
        Ok(())
    }

    pub fn read_dir(path: impl AsRef<Path>) -> io::Result<impl Iterator<Item = io::Result<Entry>>> {
        let path = normalize(path.as_ref());
        if !path.file_is_dir() { return Err(missing()); }
        let entries = FILES.with_borrow(|files| files.iter()
            .filter(|(entry, _)| entry.parent() == Some(path.as_path()))
            .map(|(entry, data)| Ok(Entry(entry.clone(), info(data))))
            .collect::<Vec<_>>());
        Ok(entries.into_iter())
    }

    pub fn load(entries: Array) -> Result<(), JsValue> { load_at(entries, Path::new("/compta")) }

    pub fn load_at(entries: Array, root: &Path) -> Result<(), JsValue> {
        for row in entries.iter() {
            let pair = row.dyn_into::<Array>()?;
            let name = pair.get(0).as_string().ok_or_else(|| JsValue::from_str("Nom manquant"))?;
            let path = normalize(Path::new(&name));
            if !path.starts_with(root) || path == root { return Err(JsValue::from_str("Dossier incorrect")); }
            create_dir_all(path.parent().unwrap()).map_err(|error| error.to_string())?;
            write(path, pair.get(1).dyn_into::<Uint8Array>()?.to_vec()).map_err(|error| error.to_string())?;
        }
        DIRTY.set(false);
        CHANGES.with_borrow_mut(BTreeSet::clear);
        Ok(())
    }

    pub fn snapshot() -> Array { snapshot_where(|_| true) }

    pub fn snapshot_where(accept: impl Fn(&Path) -> bool) -> Array {
        let result = Array::new();
        FILES.with_borrow(|files| {
            for (name, data) in files {
                if let Some(data) = data.as_ref().filter(|_| accept(name)) {
                    let row = Array::new();
                    row.push(&JsValue::from_str(&name.to_string_lossy()));
                    row.push(&Uint8Array::from(data.as_slice()));
                    result.push(&row);
                }
            }
        });
        result
    }

    pub fn changes_under(root: &Path) -> Array {
        let changes = CHANGES.with_borrow_mut(std::mem::take);
        let result = Array::new();
        FILES.with_borrow(|files| {
            for path in changes.into_iter().filter(|path| path.starts_with(root)) {
                let row = Array::new();
                row.push(&JsValue::from_str(&path.to_string_lossy()));
                let value = files.get(&path).and_then(Option::as_ref);
                row.push(&value.map_or(JsValue::NULL, |data| Uint8Array::from(data.as_slice()).into()));
                result.push(&row);
            }
        });
        result
    }

    pub fn changed() -> bool {
        CHANGES.with_borrow_mut(BTreeSet::clear);
        DIRTY.replace(false)
    }
}
