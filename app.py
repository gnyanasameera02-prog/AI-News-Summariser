from flask import Flask, request, render_template, flash, redirect, url_for, session  # Import flash and session
import nltk
from textblob import TextBlob
from newspaper import Article
from datetime import datetime, timedelta
from urllib.parse import urlparse
import validators
import requests
from googletrans import Translator
from flask_sqlalchemy import SQLAlchemy
import os

nltk.download('punkt')

app = Flask(__name__)
app.config['SQLALCHEMY_DATABASE_URI'] = 'sqlite:///summaries.db'
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False
db = SQLAlchemy(app)

def get_website_name(url):
    # Extract the website name from the URL
    parsed_url = urlparse(url)
    domain = parsed_url.netloc
    if domain.startswith("www."):
        domain = domain[4:]
    return domain

# Define available languages for translation
def get_available_languages():
    return {
        'en': 'English',
        'es': 'Spanish',
        'fr': 'French',
        'de': 'German',
        'it': 'Italian',
        'pt': 'Portuguese',
        'ru': 'Russian',
        'zh-cn': 'Chinese (Simplified)',
        'ja': 'Japanese',
        'ko': 'Korean',
        'ar': 'Arabic',
        'hi': 'Hindi',
        'te': 'Telugu'
    }

@app.route('/', methods=['GET', 'POST'])
def index():
    available_languages = get_available_languages()
    
    if request.method == 'POST':
        url = request.form['url']
        target_language = request.form.get('target_language', 'en')
        
        # Check if the input is a valid URL
        # Use more permissive validation for Telugu news sites
        if not validators.url(url, strict_query=False):
            flash('Please enter a valid URL.')
            return redirect(url_for('index'))
        
        try:
            response = requests.get(url)
            response.raise_for_status()  # Raise an HTTPError if the HTTP request returned an unsuccessful status code
        except requests.RequestException:
            flash('Failed to download the content of the URL.')
            return redirect(url_for('index'))
        
        try:
            # Initialize the translator
            translator = Translator()
            
            # Download and process the article
            article = Article(url)
            article.download()
            article.parse()
            article.nlp()  # Perform natural language processing

            # Get article details
            title = article.title
            authors = ', '.join(article.authors)
            if not authors:
                authors = get_website_name(url)  # Set the author field to the website name
            publish_date = article.publish_date.strftime('%B %d, %Y') if article.publish_date else "N/A"

            # Detect the language of the article
            detected_language = translator.detect(article.text).lang if article.text else 'en'
            
            # Manually adjust the summary length by selecting a certain number of sentences
            article_text = article.text
            sentences = article_text.split('.')
            max_summarized_sentences = 5  # Adjust the number of sentences as needed
            summary = '.'.join(sentences[:max_summarized_sentences])

            # Translate the summary if needed
            if target_language != detected_language and summary:
                translated_summary = translator.translate(summary, src=detected_language, dest=target_language).text
                translated_title = translator.translate(title, src=detected_language, dest=target_language).text
            else:
                translated_summary = summary
                translated_title = title

            top_image = article.top_image  # Get the top image URL

            # Sentiment analysis (always performed on original text)
            analysis = TextBlob(article.text)
            polarity = analysis.sentiment.polarity  # Get the polarity value

            if summary == "":
                flash('Please enter a valid URL.')
                return redirect(url_for('index'))

            if polarity > 0:
                sentiment = 'happy 😊'
            elif polarity < 0:
                sentiment = 'sad 😟'
            else:
                sentiment = 'neutral 😐'
                
            # Save the summary to the database
            new_summary = Summary(
                url=url,
                title=translated_title,
                summary=translated_summary,
                authors=authors,
                publish_date=publish_date,
                sentiment=sentiment,
                top_image=top_image,
                language=target_language
            )
            db.session.add(new_summary)
            db.session.commit()

            return render_template('index.html', 
                                title=translated_title, 
                                authors=authors, 
                                publish_date=publish_date, 
                                summary=translated_summary, 
                                top_image=top_image, 
                                sentiment=sentiment, 
                                available_languages=available_languages,
                                selected_language=target_language,
                                original_language=detected_language)
        except Exception as e:
            flash(f'An error occurred: {str(e)}')
            return redirect(url_for('index'))

    return render_template('index.html', available_languages=available_languages, selected_language='en')

# Define the Summary model for storing past summaries
class Summary(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    url = db.Column(db.String(500), nullable=False)
    title = db.Column(db.String(200), nullable=False)
    summary = db.Column(db.Text, nullable=False)
    authors = db.Column(db.String(200))
    publish_date = db.Column(db.String(50))
    sentiment = db.Column(db.String(50))
    top_image = db.Column(db.String(500))
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    language = db.Column(db.String(10), default='en')

# Create a route to view past summaries
@app.route('/history')
def history():
    # Get summaries from the past 7 days
    seven_days_ago = datetime.utcnow() - timedelta(days=7)
    summaries = Summary.query.filter(Summary.created_at >= seven_days_ago).order_by(Summary.created_at.desc()).all()
    return render_template('history.html', summaries=summaries)

app.secret_key = 'your_secret_key'

with app.app_context():
    db.create_all()

if __name__ == '__main__':
    app.run(debug=True)