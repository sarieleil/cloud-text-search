from flask import Flask, render_template, request, jsonify
import os
import re
import json
from collections import defaultdict, Counter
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

# Language profiles (letter frequency patterns)
LANGUAGE_PROFILES = {
    'english': {
        'e': 12.70, 't': 9.06, 'a': 8.17, 'o': 7.51, 'i': 6.97,
        'n': 6.75, 's': 6.33, 'h': 6.09, 'r': 5.99, 'd': 4.25,
        'l': 4.03, 'c': 2.78, 'u': 2.76, 'm': 2.41, 'w': 2.36
    },
    'french': {
        'e': 14.72, 's': 7.90, 'a': 7.64, 'i': 7.46, 't': 7.24,
        'n': 7.09, 'r': 6.55, 'u': 6.31, 'l': 5.46, 'o': 5.38,
        'd': 3.67, 'c': 3.18, 'p': 3.03, 'm': 2.97, 'v': 1.83
    },
    'spanish': {
        'e': 13.68, 'a': 12.53, 'o': 8.68, 's': 7.98, 'r': 6.87,
        'n': 6.71, 'i': 6.25, 'd': 5.86, 'l': 4.97, 'c': 4.68,
        't': 4.63, 'u': 3.93, 'm': 3.15, 'p': 2.51, 'b': 1.42
    },
    'german': {
        'e': 17.40, 'n': 9.78, 'i': 7.55, 's': 7.27, 'r': 7.00,
        'a': 6.51, 't': 6.15, 'd': 5.08, 'h': 4.76, 'u': 4.35,
        'l': 3.44, 'c': 3.06, 'g': 3.01, 'm': 2.53, 'o': 2.51
    }
}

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
    
    def calculate_letter_frequency(self, text):
        """Calculate letter frequency in text"""
        # Only count letters, ignore case
        letters_only = ''.join(c.lower() for c in text if c.isalpha())
        
        if not letters_only:
            return {}
        
        # Count each letter
        letter_counts = Counter(letters_only)
        total_letters = len(letters_only)
        
        # Convert to percentages
        frequency = {letter: (count / total_letters * 100) 
                    for letter, count in letter_counts.items()}
        
        return dict(sorted(frequency.items(), key=lambda x: x[1], reverse=True))
    
    def detect_language(self, frequency):
        """Detect language based on letter frequency"""
        if not frequency:
            return 'unknown', 0.0
        
        best_match = 'unknown'
        best_score = float('inf')
        
        # Compare with each language profile
        for lang, profile in LANGUAGE_PROFILES.items():
            # Calculate difference score
            score = 0
            for letter in 'abcdefghijklmnopqrstuvwxyz':
                text_freq = frequency.get(letter, 0)
                profile_freq = profile.get(letter, 0)
                score += abs(text_freq - profile_freq)
            
            if score < best_score:
                best_score = score
                best_match = lang
        
        # Calculate confidence (inverse of difference, normalized)
        confidence = max(0, 100 - best_score)
        
        return best_match, round(confidence, 2)
    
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
                content = f.read()
                lines = content.split('\n')
            
            # Calculate letter frequency and detect language
            letter_freq = self.calculate_letter_frequency(content)
            detected_lang, confidence = self.detect_language(letter_freq)
            
            # Get top 10 most frequent letters
            top_letters = dict(list(letter_freq.items())[:10])
            
            self.documents[doc_id] = {
                'filepath': filepath,
                'filename': os.path.basename(filepath),
                'total_lines': len(lines),
                'letter_frequency': top_letters,
                'detected_language': detected_lang,
                'language_confidence': confidence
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
            
            doc_info = self.documents[doc_id]
            results.append({
                'document': doc_info['filename'],
                'score': data['score'],
                'total_lines': doc_info['total_lines'],
                'detected_language': doc_info['detected_language'],
                'language_confidence': doc_info['language_confidence'],
                'letter_frequency': doc_info['letter_frequency'],
                'matches': unique_contexts
            })
        
        return results
    
    def get_stats(self):
        """Get indexing statistics"""
        return {
            'total_documents': len(self.documents),
            'total_unique_words': len(self.inverted_index),
            'documents': [
                {
                    'filename': doc['filename'],
                    'language': doc['detected_language'],
                    'confidence': doc['language_confidence'],
                    'top_letters': doc['letter_frequency']
                }
                for doc in self.documents.values()
            ]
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
