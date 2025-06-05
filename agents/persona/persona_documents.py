import os
import glob
import logging

def resolve_doc_path(doc_name):
    """
    Resolves a document name to its full path in the guides directory.
    If doc_name is already a full path, it returns it unchanged.
    If doc_name is just a name (without .md extension), it adds the extension and resolves the path.
    
    Args:
        doc_name (str): Document name or path
        
    Returns:
        str: Full path to the document
    """
    # If it's already a full path, return it
    if os.path.isabs(doc_name) and os.path.exists(doc_name):
        return doc_name
        
    # Get the guides directory
    docs_dir = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'guides')
    
    # If the name doesn't end with .md, add it
    if not doc_name.lower().endswith('.md'):
        doc_name = f"{doc_name}.md"
    
    # If the name contains path separators, use it as is (relative to docs_dir)
    if os.path.sep in doc_name:
        full_path = os.path.join(docs_dir, doc_name)
    else:
        # Otherwise, assume it's just the filename
        full_path = os.path.join(docs_dir, doc_name)
    
    return full_path


def load_builtin_docs(specified_docs=[]):
    """Load all markdown files from the guides folder and return them as a string."""
    docs_content = ""
    docs_dir = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'guides')
    
    if not os.path.exists(docs_dir):
        os.makedirs(docs_dir)
        return ""  # No docs available yet
    
    # Get all markdown files in the guides directory
    md_files = glob.glob(os.path.join(docs_dir, '*.md'))
    
    # Sort files alphabetically to ensure consistent order
    md_files.sort()
    
    if len(specified_docs) > 0:
        # Read and concatenate the content of each file
        for doc in specified_docs:
            # Resolve the document path
            md_file = resolve_doc_path(doc)
            logging.info(f"Loading document: {doc} from {md_file}")
            try:
                with open(md_file, 'r', encoding='utf-8') as f:
                    filename = os.path.basename(md_file)
                    docs_content += f"\n\n## {filename}\n\n"
                    docs_content += f.read()
            except Exception as e:
                logging.info(f"Error reading {md_file}: {e}")
        
        return docs_content
        
    # Read and concatenate the content of each file
    for md_file in md_files:
        logging.info(md_file)
        try:
            with open(md_file, 'r', encoding='utf-8') as f:
                filename = os.path.basename(md_file)
                docs_content += f"\n\n## {filename}\n\n"
                docs_content += f.read()
        except Exception as e:
            logging.info(f"Error reading {md_file}: {e}")
    
    return docs_content
