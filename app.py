from flask import Flask, render_template, request, jsonify
import os
import re
import json
from collections import defaultdict
import string

app = Flask(__name__)

# Configuration
DOCUMENTS_FOLDER = 'documents'
INDEX_FILE = 'inverted_index.json'

# Stop words (common English words to ignore)
STOP_WORDS = set([
    'the', 'be', 'to', 'of', 'and', 'a', 'in', 'that', 'have', 'i',
    'it', 'for', 'not', 'on', 'with', 'he', 'as', 'you', 'do', 'at',
    'this', 'but', 'his', 'by', 'from', 'they', 'we', 'say', 'her', 'she',
    'or', 'an', 'will', 'my', 'one', 'all', 'would', 'there', 'their',
    'what', 'so', 'up', 'out', 'if', 'about', 'who', 'get', 'which', 'go',
    'me', 'when', 'make', 'can', 'like', 'time', 'no', 'just', 'him', 'know',
    'take', 'people', 'into', 'year', 'your', 'good', 'some', 'could', 'them',
    'see', 'other', 'than', 'then', 'now', 'look', 'only', 'come', 'its', 'over',
    'think', 'also', 'back', 'after', 'use', 'two', 'how', 'our', 'work',
    'first', 'well', 'way', 'even', 'new', 'want', 'because', 'any', 'these',
    'give', 'day', 'most', 'us', 'is', 'was', 'are', 'been', 'has', 'had',
    'were', 'said', 'did', 'having', 'may', 'should', 'am', 'being'
])

class SimpleSearchEngine:
    def __init__(self):
        self.inverted_index = defaultdict(lambda: defaultdict(list))
        self.documents = {}
        
    def simple_stem(self, word):
        """Simple stemming - removes common suffixes"""
        if len(word) < 4:
            return word
        
        # Remove common suffixes
        suffixes = ['ing', 'ed', 'es', 's', 'ly', 'er', 'est', 'tion', 'ness', 'ment']
        for suffix in suffixes:
            if word.endswith(suffix):
                stem = word[:-len(suffix)]
                if len(stem) >= 3:
                    return stem
        return word
    
    def preprocess_text(self, text):
        """Clean and tokenize text"""
        # Convert to lowercase
        text = text.lower()
        
        # Remove non-ASCII characters
        text = ''.join(char if ord(char) < 128 else ' ' for char in text)
        
        # Remove punctuation
        text = text.translate(str.maketrans(string.punctuation, ' ' * len(string.punctuation)))
        
        # Split into words
        words = text.split()
        
        # Remove stop words and apply stemming
        processed_words = []
        for word in words:
            if word not in STOP_WORDS and len(word) > 2:
                stemmed = self.simple_stem(word)
                processed_words.append(stemmed)
        
        return processed_words
    
    def index_document(self, doc_id, filepath):
        """Index a single document"""
        try:
            with open(filepath, 'r', encoding='utf-8', errors='ignore') as f:
                lines = f.readlines()
            
            self.documents[doc_id] = {
                'filepath': filepath,
                'filename': os.path.basename(filepath),
                'total_lines': len(lines)
            }
            
            for line_num, line in enumerate(lines, 1):
                words = self.preprocess_text(line)
                
                for position, word in enumerate(words):
                    self.inverted_index[word][doc_id].append({
                        'line': line_num,
                        'position': position,
                        'context': line.strip()
                    })
            
            return True
        except Exception as e:
            print(f"Error indexing {filepath}: {e}")
            return False
    
    def index_all_documents(self, folder_path):
        """Index all text files in the folder"""
        if not os.path.exists(folder_path):
            os.makedirs(folder_path)
            return 0
        
        count = 0
        for filename in os.listdir(folder_path):
            if filename.endswith('.txt'):
                filepath = os.path.join(folder_path, filename)
                if self.index_document(filename, filepath):
                    count += 1
        
        return count
    
    def search(self, query, max_results=50):
        """Search for documents matching the query"""
        # Preprocess query
        query_words = self.preprocess_text(query)
        
        if not query_words:
            return []
        
        # Find documents containing all query words
        doc_scores = defaultdict(lambda: {'score': 0, 'matches': []})
        
        for word in query_words:
            if word in self.inverted_index:
                for doc_id, occurrences in self.inverted_index[word].items():
                    doc_scores[doc_id]['score'] += len(occurrences)
                    doc_scores[doc_id]['matches'].extend(occurrences)
        
        # Sort by relevance score
        results = []
        for doc_id, data in sorted(doc_scores.items(), 
                                   key=lambda x: x[1]['score'], 
                                   reverse=True)[:max_results]:
            
            # Get unique contexts (limit to top 5 per document)
            unique_contexts = []
            seen_lines = set()
            for match in data['matches']:
                if match['line'] not in seen_lines and len(unique_contexts) < 5:
                    unique_contexts.append(match)
                    seen_lines.add(match['line'])
            
            results.append({
                'document': self.documents[doc_id]['filename'],
                'score': data['score'],
                'total_lines': self.documents[doc_id]['total_lines'],
                'matches': unique_contexts
            })
        
        return results
    
    def get_stats(self):
        """Get indexing statistics"""
        return {
            'total_documents': len(self.documents),
            'total_unique_words': len(self.inverted_index),
            'documents': list(self.documents.keys())
        }

# Initialize search engine
search_engine = SimpleSearchEngine()

@app.route('/')
def index():
    """Main page"""
    return render_template('index.html')

@app.route('/api/index', methods=['POST'])
def build_index():
    """Build or rebuild the search index"""
    count = search_engine.index_all_documents(DOCUMENTS_FOLDER)
    stats = search_engine.get_stats()
    return jsonify({
        'success': True,
        'documents_indexed': count,
        'stats': stats
    })

@app.route('/api/search', methods=['GET'])
def search():
    """Search for documents"""
    query = request.args.get('q', '')
    
    if not query:
        return jsonify({'error': 'No query provided'}), 400
    
    results = search_engine.search(query)
    
    return jsonify({
        'query': query,
        'total_results': len(results),
        'results': results
    })

@app.route('/api/stats', methods=['GET'])
def stats():
    """Get index statistics"""
    return jsonify(search_engine.get_stats())

@app.route('/api/upload', methods=['POST'])
def upload_file():
    """Upload a text file to be indexed"""
    if 'file' not in request.files:
        return jsonify({'error': 'No file provided'}), 400
    
    file = request.files['file']
    if file.filename == '' or not file.filename.endswith('.txt'):
        return jsonify({'error': 'Invalid file. Only .txt files allowed'}), 400
    
    # Save file
    filepath = os.path.join(DOCUMENTS_FOLDER, file.filename)
    file.save(filepath)
    
    # Index the new document
    if search_engine.index_document(file.filename, filepath):
        return jsonify({
            'success': True,
            'message': f'File {file.filename} uploaded and indexed successfully'
        })
    else:
        return jsonify({'error': 'Failed to index document'}), 500

if __name__ == '__main__':
    # Create documents folder if it doesn't exist
    if not os.path.exists(DOCUMENTS_FOLDER):
        os.makedirs(DOCUMENTS_FOLDER)
    
    # Auto-index on startup
    count = search_engine.index_all_documents(DOCUMENTS_FOLDER)
    print(f"Indexed {count} documents on startup")
    
    app.run(host='0.0.0.0', port=5000, debug=True)
