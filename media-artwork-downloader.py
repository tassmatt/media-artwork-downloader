import os
import sys
import yaml
import requests
import json
import itertools
import threading
import time
import argparse
from rich.progress import Progress
from shutil import copy


VERSION = "1.0.4"
CONFIG_FILE = "config.json"

def load_config():
    try:
        with open(CONFIG_FILE, 'r') as file:
            return json.load(file)
    except:
        return {}

config = load_config()

DOWNLOADS_DIRECTORY = config.get("download_path", f"{os.path.expanduser('~user')}")
TMDB_API_KEY = config.get("tmdb_api_key", "")
TVDB_API_KEY = config.get("tvdb_api_key", "")
TVDB_PIN = config.get("tvdb_pin", "")
SHOWS_DIRECTORY = config.get("shows_directory", "")
MOVIES_DIRECTORY = config.get("movies_directory", "")
DOWNLOAD_LIST_LOCATION = config.get("download_list_location", "")
TOKEN = None

print(f"✓ Successfully loaded config file.")






class YAMLManager:
    def __init__(self):
        self.parsed_yaml = {}

    def load(self, yaml_dir):
        """Load YAML file"""
        try:
            self.parsed_yaml = yaml.safe_load(yaml_dir)
            print(f"✓ Successfully parsed YAML data.")
        except yaml.YAMLError as e:
            print(f"Failed to parse YAML: {e}")
        return None
    
    def save(self):
        """Save data to YAML file"""
        pass

    def get(self, key_path, default=None):
        """Get a configuration value using dot notation"""
        keys = key_path.split('.')
        value = self.parsed_yaml

        for key in keys:

            # check if its an int and convert
            if key.isdigit():
                key = int(key)
            
            if isinstance(value, dict) and key in value:
                value = value[key]
            else:
                return default

        return value





    
    
    def get_all_shows(self):
        return self.get("shows")
    
    def get_show(self, id):
        return self.get(f"shows.{id}")

    def get_all_movies(self):
        return self.get("movies")

    def get_movie(self, id):
        return self.get(f"movies.{id}")
    
    


    
    ### don't touch -- works perfectly
    def get_show_file_count(self, id):
        count = 0
        show_data = self.get(f"shows.{id}")
        count += len(show_data) - 1  # Subtract 1 because the 'seasons:' element is included in the len() calculation; that's not a file so it's not counted
        for season_id, season_data in (show_data.get("seasons").items() if show_data.get("seasons") else []):
            count += len(season_data) - 1 # Subtract 1 because the 'episodes:' element is included in the len() calculation; that's not a file so it's not counted
            for episode_id, episode_data in (season_data.get("episodes").items() if season_data.get("episodes") else []):
                count += len(episode_data)
        
        return count

    ### don't touch -- works perfectly
    def get_shows_total_file_count(self):
        count = 0
        for show_id, show_data in self.get("shows").items():
            count += len(show_data) - 1  # Subtract 1 because the 'seasons:' element is included in the len() calculation; that's not a file so it's not counted
            for season_id, season_data in (show_data.get("seasons").items() if show_data.get("seasons") else []):
                count += len(season_data) - 1 # Subtract 1 because the 'episodes:' element is included in the len() calculation; that's not a file so it's not counted
                for episode_id, episode_data in (season_data.get("episodes").items() if season_data.get("episodes") else []):
                    count += len(episode_data)

        return count

    ### don't touch -- works perfectly
    def get_movies_total_file_count(self):
        count = 0
        for id, data in self.get("movies").items():
            count += len(data)  # Count the files associated with each movie (poster, background, etc.)

        return count








def download_image(args, url, dest_path):
    try:
        r = requests.get(url, stream=True, timeout=10)
        if r.status_code == 200:
            with open(dest_path, 'wb') as f:
                for chunk in r.iter_content(1024):
                    f.write(chunk)
        # if (args.verbose):
        #     print(f"    - Downloaded: {dest_path}")
    except Exception as e:
        if (args.verbose):
            print(f"    > An error occurred: {e}")

def import_image(args, src_path, dest_path):
    try:
        if (os.path.isfile(dest_path)):
            if (args.overwrite):
                copy(src_path, dest_path)
            #     if (args.verbose):
            #         print(f"    - Overwritten")
            # else:
            #     if (args.verbose):
            #         print(f"    - Already exists (skipped)")
        else:
            copy(src_path, dest_path)
            # if (args.verbose):
            #     print(f"    - Synced")
    except Exception as e:
        if (args.verbose):
            print(f"    > Failed to sync: {e}")

def get_title_year_from_filename(filename):
    base_name = os.path.splitext(filename)[0]
    if '(' in base_name and ')' in base_name:
        title = base_name.rsplit(' (', 1)[0].strip()
        year = base_name.rsplit(' (', 1)[1].rstrip(')').strip()
        if year.isdigit() and len(year) == 4:
            return title, year
    return None, None









def authenticate_tvdb():
    global TOKEN
    payload = {"apikey": TVDB_API_KEY}
    if TVDB_PIN:
        payload["pin"] = TVDB_PIN
    resp = requests.post("https://api4.thetvdb.com/v4/login", json=payload)
    if resp.ok:
        TOKEN = resp.json()["data"]["token"]
    else:
        raise Exception("TVDB Authentication failed.")

def get_headers():
    global TOKEN
    if not TOKEN:
        authenticate_tvdb()
    return {"Authorization": f"Bearer {TOKEN}"}

def get_show_info(tvdb_id):
    resp = requests.get(f"https://api4.thetvdb.com/v4/series/{tvdb_id}", headers=get_headers())
    if resp.ok:
        data = resp.json()["data"]
        title = data.get("name", "Unknown Title").replace(":", " -")
        year = data.get("firstAired", "0000")[:4]
        return title, year
    return None, None

def get_episode_titles(data_id, season_number):
    result = {}
    page = 0
    while True:
        resp = requests.get(
            f"https://api4.thetvdb.com/v4/series/{data_id}/episodes/default",
            headers=get_headers(),
            params={"page": page}
        )
        if not resp.ok:
            break
        data = resp.json()
        episodes = data.get("data", {}).get("episodes", []) if isinstance(data.get("data"), dict) else data.get("data", [])
        for ep in episodes:
            if ep.get("seasonNumber") == season_number:
                ep_num = str(ep.get("number"))
                ep_title = ep.get("name", "").strip()
                if ep_num and ep_title:
                    result[ep_num] = ep_title
        if not data.get("links", {}).get("next"):
            break
        page += 1
    return result

def get_movie_info(tmdb_id):
    url = f"https://api.themoviedb.org/3/movie/{tmdb_id}?api_key={TMDB_API_KEY}"
    resp = requests.get(url)
    if resp.ok:
        data = resp.json()
        title = data["original_title"].replace(":", " -")
        year = data["release_date"][:4]
        return title, year
    return None, None











def pull_movie_images(yaml_manager, args):
    # process movies
    movies = yaml_manager.get("movies").items()
    pulled = 0
    skipped = 0

    print(f"[Movies | Movie Count: {len(movies)} | Image Count: {yaml_manager.get_movies_total_file_count()}]")
    with Progress() as progress:
        t = progress.add_task("Pulling movie images... ", total=len(movies))
        
        # iterate through movies, grab info and images
        for id, data in movies:
            progress.update(t, advance=1)

            title, year = get_movie_info(id)
            if not title or not year:
                print(f"✗ [tmdb-{id}] Could not retrieve movie title/year data")
                skipped += len(data)
                continue
            local_file_name = f"{title} ({year}) [tmdb-{id}]"
            output = f"+ [tmdb-{id}] {title} ({year})"

            # skip if it doesn't match the string_match argument
            if args.string_match and args.string_match not in title:
                output = f"✗ [tmdb-{id}] {title} ({year})"
                if args.verbose:
                    print(f"{output} -- Title does not contain \"{args.string_match}\"")
                else:
                    print(output)
                skipped += len(data)
                continue





            # download movie poster
            poster_url = data.get("url_poster")
            if poster_url:
                file_ext = os.path.splitext(poster_url)[1] or ".jpg"
                local_poster_dest = os.path.join(DOWNLOADS_DIRECTORY, f"{local_file_name}-poster{file_ext}")
                if args.overwrite or not os.path.isfile(local_poster_dest):
                    download_image(args, poster_url, local_poster_dest)
                    pulled += 1
                    if (args.verbose):
                        output += "\n     ✓ Poster"
                else:
                    skipped += 1
                    if (args.verbose):
                        output += "\n     ✗ Poster -- File already exists"
        
            # download movie background
            background_url = data.get("url_background")
            if background_url:
                file_ext = os.path.splitext(background_url)[1] or ".jpg"
                local_background_dest = os.path.join(DOWNLOADS_DIRECTORY, f"{local_file_name}-background{file_ext}")
                if args.overwrite or not os.path.isfile(local_background_dest):
                    download_image(args, background_url, local_background_dest)
                    pulled += 1
                    if (args.verbose):
                        output += "\n     ✓ Background"
                else:
                    skipped += 1
                    if (args.verbose):
                        output += "\n     ✗ Background -- File already exists"
            
            print(output)

    print(f"Total files processed: {pulled + skipped} | Pulled: {pulled} | Skipped: {skipped}")
    print()


def pull_show_images(yaml_manager, args):
    # process tv shows
    shows = yaml_manager.get("shows").items()
    pulled = 0
    skipped = 0

    print(f"[TV Shows | Show Count: {len(shows)} | Image Count: {yaml_manager.get_shows_total_file_count()}]")
    with Progress() as progress:
        t = progress.add_task("Pulling TV show images... ", total=len(shows))

        # iterate through shows, grab title and year data
        for id, data in shows:
            title, year = get_show_info(id)
            if not title or not year:
                print(f"✗ [tvdb-{id}] Could not retrieve show title/year data")
                skipped += yaml_manager.get_show_file_count(id)
                progress.update(t, advance=1)
                continue
            
            # check if the year is a part of the pulled title
            if year in title:
                title = title.replace(f"({year})", "").strip()

            local_file_name = f"{title} ({year}) [tvdb-{id}]"
            output = f"+ [tvdb-{id}] {title} ({year})"

            # skip if it doesn't match the string_match argument
            if args.string_match and args.string_match not in title:
                output = f"✗ [tmdb-{id}] {title} ({year})"
                if args.verbose:
                    print(f"{output} -- Title does not contain \"{args.string_match}\"")
                else:
                    print(output)
                skipped += yaml_manager.get_show_file_count(id)
                progress.update(t, advance=1)
                continue





            # download tv show poster
            poster_url = data.get("url_poster")
            if poster_url:
                file_ext = os.path.splitext(poster_url)[1] or ".jpg"
                local_poster_dest = os.path.join(DOWNLOADS_DIRECTORY, f"{local_file_name}-poster{file_ext}")
                if args.overwrite or not os.path.isfile(local_poster_dest):
                    download_image(args, poster_url, local_poster_dest)
                    pulled += 1
                    if (args.verbose):
                        output += "\n     ✓ Poster"
                else:
                    skipped += 1
                    if (args.verbose):
                        output += "\n     ✗ Poster -- File already exists"
        
            # download tv show background
            background_url = data.get("url_background")
            if background_url:
                file_ext = os.path.splitext(background_url)[1] or ".jpg"
                local_background_dest = os.path.join(DOWNLOADS_DIRECTORY, f"{local_file_name}-background{file_ext}")
                if args.overwrite or not os.path.isfile(local_background_dest):
                    download_image(args, background_url, local_background_dest)
                    pulled += 1
                    if (args.verbose):
                        output += "\n     ✓ Background"
                else:
                    skipped += 1
                    if (args.verbose):
                        output += "\n     ✗ Background -- File already exists"

            # download season posters and episode thumbnails
            for season_num, season_data in data.get("seasons", {}).items():
                season_poster_url = season_data.get("url_poster")
                if season_poster_url:
                    file_ext = os.path.splitext(season_poster_url)[1] or ".jpg"
                    season_poster_name = f"{local_file_name}-S{int(season_num):02}-poster{file_ext}"
                    local_destination = os.path.join(DOWNLOADS_DIRECTORY, season_poster_name)
                    if args.overwrite or not os.path.isfile(local_destination):
                        download_image(args, season_poster_url, local_destination)
                        pulled += 1
                        if (args.verbose):
                            output += f"\n     ✓ Poster (Season {season_num})"
                    else:
                        skipped += 1
                        if (args.verbose):
                            output += f"\n     ✗ Poster (Season {season_num}) -- File already exists"

                for ep_num, ep_data in season_data.get("episodes", {}).items():
                    ep_url = ep_data.get("url_poster")
                    if ep_url:
                        ep_thumbnail_name = f"{local_file_name}-S{int(season_num):02}E{int(ep_num):02}-thumb.jpg"
                        local_destination = os.path.join(DOWNLOADS_DIRECTORY, ep_thumbnail_name)
                        if args.overwrite or not os.path.isfile(local_destination):
                            download_image(args, ep_url, local_destination)
                            pulled += 1
                            if (args.verbose):
                                output += f"\n     ✓ Thumbnail (Epsiode {ep_num})"
                        else:
                            skipped += 1
                            if (args.verbose):
                                output += f"\n     ✗ Thumbnail (Epsiode {ep_num}) -- File already exists"
            
            progress.update(t, advance=1)
            print(output)

    print(f"Total files processed: {pulled + skipped} | Pulled: {pulled} | Skipped: {skipped}")
    print()








## TODO: Edit/clean up/comb through the sync functionality

def sync_library(args):
    print()
    print(f"Beginning sync to media folders...")

    with Progress() as progress:
        t = progress.add_task("Syncing... ", total=len(os.listdir(DOWNLOADS_DIRECTORY)))

        for root, dirs, files in os.walk(DOWNLOADS_DIRECTORY):
            for file in files:
                if file.endswith(('.jpg', '.png', '.jpeg')):
                    file_ext = os.path.splitext(file)[1] or ".jpg"
                    src_path = os.path.join(root, file)

                    # Skip if it doesn't match the string_match argument
                    if args.string_match and args.string_match not in src_path:
                        progress.update(t, advance=1)
                        continue

                    # Determine if it's a movie or TV show based on filename
                    if '[tmdb-' in file:
                        # Movie
                        if (args.shows_only):
                            progress.update(t, advance=1)
                            continue
                        title_year = file.rsplit(' [tmdb-', 1)[0]
                        title_year_cleaned = title_year.replace(" - ", " ", 1)
                        media_folder = os.path.join(MOVIES_DIRECTORY, title_year)
                        media_folder_cleaned = os.path.join(MOVIES_DIRECTORY, title_year_cleaned)
                    elif '[tvdb-' in file:
                        # TV Show
                        if (args.movies_only):
                            progress.update(t, advance=1)
                            continue
                        title_year = file.rsplit(' [tvdb-', 1)[0]
                        title_year_cleaned = title_year.replace(" - ", " ", 1)
                        media_folder = os.path.join(SHOWS_DIRECTORY, title_year)
                        media_folder_cleaned = os.path.join(SHOWS_DIRECTORY, title_year_cleaned)
                    else:
                        progress.update(t, advance=1)
                        continue  # Not a recognized format

                    
                    if not os.path.isdir(media_folder):
                        if (args.verbose):
                            print(f"    > Media folder does not exist: [{title_year}]")
                        if ' - ' in title_year:
                            if (args.verbose):
                                print(f"    > Attempting alternate title format...")
                            if not os.path.isdir(media_folder_cleaned):
                                if (args.verbose):
                                    print(f"    > Media folder does not exist: [{media_folder_cleaned}]")
                                progress.update(t, advance=1)
                                continue  # Alternate media folder also doesn't exist; skip
                            else:
                                media_folder = media_folder_cleaned
                        else:
                            progress.update(t, advance=1)
                            continue  # Media folder doesn't exist; skip

                    # Determine destination path
                    if '-poster' in file:
                        if ']-S' in file:
                            # Season poster
                            season_part = file.rsplit(']-S', 1)[1]
                            season_number = season_part.split('-')[0]
                            season_folder = os.path.join(media_folder, f"Season {int(season_number):02}")
                            if not os.path.isdir(season_folder):
                                if (args.verbose):
                                    print(f"    > Season folder does not exist: [{season_folder}]")
                                progress.update(t, advance=1)
                                continue  # Season folder doesn't exist; skip
                            dest_path = os.path.join(season_folder, f"poster{file_ext}")
                        else:
                            dest_path = os.path.join(media_folder, f"poster{file_ext}")
                    elif '-background' in file:
                        dest_path = os.path.join(media_folder, f"background{file_ext}")
                    elif '-thumb' in file:
                        # Episode thumbnail
                        thumb_part = file.rsplit('-thumb', 1)[0]
                        
                        season_episode_part = thumb_part.rsplit(']-S', 1)[1]
                        season_number = season_episode_part.split('E')[0]
                        episode_number = season_episode_part.split('E')[1]
                        season_folder = os.path.join(media_folder, f"Season {int(season_number):02}")
                        if not os.path.isdir(season_folder):
                            if (args.verbose):
                                print(f"    > Season folder does not exist: [{season_folder}]")
                            progress.update(t, advance=1)
                            continue  # Season folder doesn't exist; skip
                        # Find the corresponding video file
                        for item in os.listdir(season_folder):
                            file_name_no_ext = os.path.splitext(item)[0]
                            if os.path.splitext(item)[1] == ".mkv" and f" - S{int(season_number):02}E{int(episode_number):02} - " in file_name_no_ext:
                                dest_path = os.path.join(season_folder, f"{file_name_no_ext}.jpg")
                                break
                        else:
                            if (args.verbose):
                                print(f"    > No matching episode media file found: [{thumb_part}]")
                            progress.update(t, advance=1)
                            continue  # No matching video file found; skip
                    else:
                        progress.update(t, advance=1)
                        continue  # Not a poster, background, or thumbnail

                    import_image(args, src_path, dest_path)
                    print(f"✓ {file}")
                    progress.update(t, advance=1)
        
    print(f"Syncing complete.")












def main():
    parser = argparse.ArgumentParser(description="Download media images based on YAML configuration.")

    parser.add_argument('mode', choices=['full', 'pull', 'sync'])
    parser.add_argument('-v', '--verbose', action='store_true', help='Enable verbose output')
    parser.add_argument('-o', '--overwrite', action='store_true', help='Overwrites any local files that already exist')
    parser.add_argument('-s', '--shows-only', action='store_true', help='Only process TV shows')
    parser.add_argument('-m', '--movies-only', action='store_true', help='Only process movies')
    parser.add_argument('--string_match', action='store', help='Process only the files that contain the specified string in their filename (case-sensitive)')

    args = parser.parse_args()

    if (args.mode != 'sync'):
        with open(DOWNLOAD_LIST_LOCATION, "r") as file:
            yaml_manager = YAMLManager()
            yaml_manager.load(file)
            print()

            if not args.shows_only:
                pull_movie_images(yaml_manager, args)
            if not args.movies_only:
                pull_show_images(yaml_manager, args)

    if (args.mode != 'pull'):
        sync_library(args)




if __name__ == "__main__":
    main()
