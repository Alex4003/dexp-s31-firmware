"""Host-side feasibility model: metadata and virtual grouping, no firmware writes.

Supports FB2 title-info and EPUB package metadata. It does not scan a device or
modify books. Target firmware needs its own bounded streaming parser/index I/O.
"""
from dataclasses import dataclass
from pathlib import PureWindowsPath
from io import BytesIO
import xml.etree.ElementTree as ET
import zipfile,unicodedata

def clean(s):return ' '.join(unicodedata.normalize('NFC',s or '').split())
def key(s):return clean(s).casefold()
def local(tag):return tag.rsplit('}',1)[-1]
def value(element):return clean(''.join(element.itertext()))
def unique(values):
    result={}
    for v in values:
        if clean(v):result.setdefault(key(v),clean(v))
    return tuple(result.values())

@dataclass(frozen=True)
class Book:
    path:str
    title:str
    authors:tuple=()
    genres:tuple=()
    metadata_source:str='filename'

def fb2_metadata(data,path):
    # Bounded proof-of-concept prefix; production must bound streaming work and
    # retain a visible 'metadata unavailable' state for oversized/invalid input.
    stack=[]
    for event,e in ET.iterparse(BytesIO(data[:1024*1024]),events=('start','end')):
        if event=='start':stack.append(local(e.tag));continue
        if stack==['FictionBook','description','title-info']:
            authors=[];genres=[];title=''
            for child in e:
                tag=local(child.tag)
                if tag=='book-title':title=value(child)
                elif tag=='genre':genres.append(value(child))
                elif tag=='author':
                    parts={local(x.tag):value(x) for x in child}
                    authors.append(clean(' '.join(parts.get(k,'') for k in ('last-name','first-name','middle-name'))) or parts.get('nickname',''))
            return Book(path,title or PureWindowsPath(path).stem,unique(authors),unique(genres),'fb2:title-info')
        stack.pop()
    return Book(path,PureWindowsPath(path).stem)

def epub_metadata(data,path):
    with zipfile.ZipFile(BytesIO(data)) as archive:
        def small(name,limit):
            info=archive.getinfo(name)
            if info.file_size>limit:raise ValueError('metadata exceeds bound')
            return archive.read(info)
        container=ET.fromstring(small('META-INF/container.xml',65536))
        package=next(e.attrib['full-path'] for e in container.iter() if local(e.tag)=='rootfile')
        opf=ET.fromstring(small(package,1024*1024));metadata=next(e for e in opf if local(e.tag)=='metadata')
        dc='{http://purl.org/dc/elements/1.1/}'
        title=next((value(e) for e in metadata if e.tag==dc+'title'),'')
        authors=unique(value(e) for e in metadata if e.tag==dc+'creator')
        subjects=unique(value(e) for e in metadata if e.tag==dc+'subject')
        return Book(path,title or PureWindowsPath(path).stem,authors,subjects,'epub:opf')

def groups(books,field):
    result={}
    for i,book in enumerate(books):
        if field=='folders':labels=(str(PureWindowsPath(book.path).parent),)
        elif field=='authors':labels=book.authors or ('Без автора',)
        elif field=='genres':labels=book.genres or ('Без жанра',)
        else:raise ValueError(field)
        for label in unique(labels):
            g=result.setdefault(key(label),{'label':clean(label),'book_ids':[]})
            g['book_ids'].append(i)
    return sorted(result.values(),key=lambda g:key(g['label']))

def packed_budget_model(books):
    """Explicit layout estimate, not measured firmware RAM or device speed."""
    strings=set();links=0;group_count=0
    for b in books:strings.update((b.path,b.title,*b.authors,*b.genres))
    for field in ('authors','genres','folders'):
        gs=groups(books,field);group_count+=len(gs);links+=sum(len(g['book_ids']) for g in gs);strings.update(g['label'] for g in gs)
    return {'records':len(books),'record_bytes':64*len(books),'string_pool_bytes':sum(len(s.encode('utf-8'))+1 for s in strings),
            'group_table_bytes':16*group_count,'membership_bytes':4*links,'header_bytes':64,
            'kind':'packed-layout sizing model; excludes allocator, parser, page buffers and covers'}
