# praccel/assignment/utils.py
import time
import json
import subprocess
import aiohttp

import azure.cognitiveservices.speech as speechsdk, json, tempfile
import requests
import threading
from django.conf import settings

from config.settings.base import AZURE_SPEECH_BASE_URL, AZURE_SPEECH_SUBSCRIPTION_KEY, AZURE_REGION

"""
def content_directory_path(instance, filename):
    upload_to = "reading_content/expert_audio/"
    if(instance.textbook_chapter):
        upload_to+=f"grade_{int(instance.standard.name):02d}/{instance.textbook_chapter.title}/{filename}"
    elif (
        instance.wcpm_map.upload_to
        and instance.wcpm_map.upload_to != ""
        and instance.wcpm_map.upload_to[-1] != "/"
    ):
        upload_to += instance.wcpm_map.upload_to + "/"
    elif instance.wcpm_map.upload_to and instance.wcpm_map.upload_to != "":
        upload_to += instance.wcpm_map.upload_to
    else:
        upload_to += f"grade_{int(instance.standard.name):02d}_upto_{instance.wcpm_map.max_words:03d}_words/{filename}"
    return upload_to
"""

# updated `content_directory_path` function
def content_directory_path(instance, filename):
    """
    Generate upload path for content audio files.
    Works with both ReadingContent and ReadingContentAudios instances.
    """
    upload_to = "reading_content/expert_audio/"

    # Get the reading_content object depending on instance type
    if hasattr(instance, "reading_content"):
        # Instance is ReadingContentAudios
        reading_content = instance.reading_content
    else:
        # Instance is ReadingContent
        reading_content = instance

    # Now use reading_content to access attributes
    if reading_content.textbook_chapter:
        upload_to += f"grade_{int(reading_content.standard.name):02d}/{reading_content.textbook_chapter.title}/{filename}"
    elif (
        reading_content.wcpm_map
        and reading_content.wcpm_map.upload_to
        and reading_content.wcpm_map.upload_to != ""
    ):
        if reading_content.wcpm_map.upload_to[-1] != "/":
            upload_to += reading_content.wcpm_map.upload_to + "/"
        else:
            upload_to += reading_content.wcpm_map.upload_to
    else:
        upload_to += f"grade_{int(reading_content.standard.name):02d}_upto_{reading_content.wcpm_map.max_words:03d}_words/{filename}"

    return upload_to


def get_pronounciation_result(recording):
    speech_config = speechsdk.SpeechConfig(
        subscription="fe3a3bbaa91a445a8e7b738056ade83f", region="eastus"
    )

    audio_config = speechsdk.audio.AudioConfig(
        filename=r"/home/ubuntu/apps/praccel-backend-new/praccel/assignment/"
        r"sample_audio/jeevika_3_amritha_prestudy_1.wav"
    )
    # audio_config = speechsdk.audio.AudioConfig(
    #     filename="https://praccel.s3.amazonaws.com/media/reading_content/expert_audio/this_is_vivek.wav?X-Amz-Algorithm=AWS4-HMAC-SHA256&X-Amz-Credential=AKIAS6SLAUZA3EM2SPRF%2F20220927%2Fap-south-1%2Fs3%2Faws4_request&X-Amz-Date=20220927T080339Z&X-Amz-Expires=3600&X-Amz-SignedHeaders=host&X-Amz-Signature=5143e0e8f6da3091f37a99f4ab5456b7a2f31d7fd206cac5a2fea926f7929f89"
    # )

    speech_recognizer = speechsdk.SpeechRecognizer(
        speech_config=speech_config, audio_config=audio_config
    )
    if settings.USE_PRONOUNCE_ASSESSMENT:
        pronunciation_assessment_config = speechsdk.PronunciationAssessmentConfig(
            json_string='{"referenceText":"this is vivek","gradingSystem":"HundredMark",'
            '"granularity":"Phoneme","phonemeAlphabet":"IPA","nBestPhonemeCount":5}'
        )
        pronunciation_assessment_config.apply_to(speech_recognizer)
    speech_recognition_result = speech_recognizer.recognize_once_async().get()
    # speech_recognition_result = speech_recognizer.recognize_once()

    if settings.USE_PRONOUNCE_ASSESSMENT:
        # The pronunciation assessment result as a Speech SDK object
        # pronunciation_assessment_result = speechsdk.PronunciationAssessmentResult(
        #     speech_recognition_result)

        # The pronunciation assessment result as a JSON string
        pronunciation_assessment_result_json = json.loads(
            speech_recognition_result.properties.get(
                speechsdk.PropertyId.SpeechServiceResponse_JsonResult
            )
        )
    else:
        pronunciation_assessment_result_json = json.loads(
            speech_recognition_result.json
        )
    return pronunciation_assessment_result_json


# def speech_to_text(recording, locale_language="en-US"):
#     # print(f"DEBUG: Using locale language: {locale_language} for Speech-to-Text conversion")
#     headers = {
#         "Ocp-Apim-Subscription-Key": AZURE_SPEECH_SUBSCRIPTION_KEY,
#         "Content-Type": "audio/wav",
#     }
#     params = {"language": locale_language, "format": "detailed"}
#     payload = recording
#     # print(f"DEBUG: Making Azure Speech-to-Text API request with language: {params['language']}")
#     response = requests.request(
#         "POST", AZURE_SPEECH_BASE_URL, params=params, headers=headers, data=payload
#     )
#     # print(f"DEBUG: Azure Speech-to-Text API response status: {response.status_code}")
#     return response.json()
#


# FOR READ ALOUD
async def speech_to_text_rest(recording, locale_language="en-US"):
    headers = {
        "Ocp-Apim-Subscription-Key": AZURE_SPEECH_SUBSCRIPTION_KEY,
        "Content-Type": "audio/wav",
    }

    params = {
        "language": locale_language,
        "format": "detailed"
    }

    async with aiohttp.ClientSession() as session:
        async with session.post(
            AZURE_SPEECH_BASE_URL,
            params=params,
            headers=headers,
            data=recording
        ) as resp:
            result = await resp.json()
            return result


# NOT USING NOW.
def speech_to_text(recording, locale_language="en-US"):
    speech_config = speechsdk.SpeechConfig(
        subscription=AZURE_SPEECH_SUBSCRIPTION_KEY,
        region=AZURE_REGION
    )
    speech_config.speech_recognition_language = locale_language
    speech_config.output_format = speechsdk.OutputFormat.Detailed

    # write temp wav
    with tempfile.NamedTemporaryFile(delete=False, suffix=".wav") as temp:
        temp.write(recording)
        audio_path = temp.name

    audio_config = speechsdk.AudioConfig(filename=audio_path)
    recognizer = speechsdk.SpeechRecognizer(speech_config=speech_config, audio_config=audio_config)

    segments = []

    def recognized(evt):
        if evt.result.reason == speechsdk.ResultReason.RecognizedSpeech:
            res_json = json.loads(evt.result.json)
            # pick best NBest like old code
            seg = res_json["NBest"][0]["Display"]
            segments.append(seg)

    done = threading.Event()

    def stop_cb(evt):
        done.set()

    recognizer.recognized.connect(recognized)
    recognizer.session_stopped.connect(stop_cb)
    recognizer.canceled.connect(stop_cb)

    recognizer.start_continuous_recognition()
    done.wait()
    recognizer.stop_continuous_recognition()

    # return OLD format compatible output
    full_text = " ".join(segments)

    return {
        "NBest": [{"Display": full_text}]
    }


# FOR TIMED TRANSCRIPT SCRIPT
# def speech_to_text_for_script(recording, locale_language="en-US"):
#     speech_config = speechsdk.SpeechConfig(subscription=AZURE_SPEECH_SUBSCRIPTION_KEY, region=AZURE_REGION)
#     speech_config.request_word_level_timestamps()
#     speech_config.output_format = speechsdk.OutputFormat.Detailed
#     speech_config.speech_recognition_language = locale_language
#
#     with tempfile.NamedTemporaryFile(delete=False, suffix=".wav") as temp:
#         temp.write(recording)
#         audio_config = speechsdk.AudioConfig(filename=temp.name)
#
#     recognizer = speechsdk.SpeechRecognizer(speech_config=speech_config, audio_config=audio_config)
#     result = recognizer.recognize_once_async().get()
#     data = json.loads(result.json)
#     if not isinstance(data, list):
#         data = [data]
#     return data
def speech_to_text_for_script(recording, locale_language="en-US"):
    speech_config = speechsdk.SpeechConfig(
        subscription=AZURE_SPEECH_SUBSCRIPTION_KEY,
        region=AZURE_REGION,
    )

    speech_config.request_word_level_timestamps()
    speech_config.output_format = speechsdk.OutputFormat.Detailed
    speech_config.speech_recognition_language = locale_language

    with tempfile.NamedTemporaryFile(delete=False, suffix=".wav") as temp:
        temp.write(recording)
        audio_config = speechsdk.AudioConfig(filename=temp.name)

    recognizer = speechsdk.SpeechRecognizer(
        speech_config=speech_config,
        audio_config=audio_config,
    )

    results = []
    done = False

    def recognized(evt):
        if evt.result.reason == speechsdk.ResultReason.RecognizedSpeech:
            try:
                payload = json.loads(evt.result.json)
                results.append(payload)
            except Exception:
                pass

    def stop(evt):
        nonlocal done
        done = True

    recognizer.recognized.connect(recognized)
    recognizer.session_stopped.connect(stop)
    recognizer.canceled.connect(stop)

    recognizer.start_continuous_recognition()

    while not done:
        time.sleep(0.1)

    recognizer.stop_continuous_recognition()

    return results


def convert_mka_bytes_to_wav(mka_bytes):
    try:
        ffmpeg_command = [
            "ffmpeg",
            "-f",
            "matroska",
            "-i",
            "pipe:0",
            "-f",
            "wav",
            "pipe:1",
        ]
        process = subprocess.Popen(
            ffmpeg_command,
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
        )

        stdout, stderr = process.communicate(input=mka_bytes)

        if process.returncode == 0:
            return stdout  # WAV audio data in bytes
        else:
            print(f"Error during conversion: {stderr.decode('utf-8')}")

    except Exception as e:
        print(f"Error during conversion: {str(e)}")


def standardize_wav_bytes(wav_bytes):
    try:
        ffmpeg_command = [
            "ffmpeg",
            "-f",
            "s16le",  # raw PCM 16-bit little-endian
            "-ar",
            "16000",  # sample rate
            "-ac",
            "1",  # number of channels
            "-i",
            "pipe:0",
            "-f",
            "wav",
            "pipe:1",
        ]

        process = subprocess.Popen(
            ffmpeg_command,
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
        )

        stdout, stderr = process.communicate(input=wav_bytes)

        if process.returncode == 0:
            return stdout
        else:
            print(f"Error re-encoding WAV: {stderr.decode('utf-8')}")
            print(wav_bytes[:16])
    except Exception as e:
        print(f"Error in standardizing WAV: {str(e)}")


def get_mistake_word_indexes(user_string, orig_string):
    import time

    from numpy import append

    def create_list_for_picking_mistake_words(text):
        # print(' Start of create_list_for_picking_mistake_words')
        array = []
        # print('     text:',text)
        text = remove_main_punctuation(text)
        # print('     text after remove_main_punctuation: ',text)
        array = split_text_to_array(text)
        # print('     array after split: ',array)
        array = remove_empty_character(array)
        # print('     array after remove_empty_character: ',array)
        array = remove_beginning_and_ending_apostrophy(array)
        # print('     array after remove_beginning_and_ending_apostrophy: ',array)
        # print(' End of create_list_for_picking_mistake_words')
        return array

    def create_list_for_picking_full_text(text):
        # print(' Start of create_list_for_picking_full_text()')
        array = []
        array = split_text_to_array(text)
        # print('     array after the split: ',array)
        array = remove_empty_character(array)
        # print('     array after remove_empty_character(): ',array)
        # print(' End of create_list_for_picking_full_text')
        return array

    def remove_beginning_apostrophy(array):
        # print(' Start of remove_beginning_apostrophy')
        # Updating list_of_indices_of_apostrophy
        # print('array',array)
        # list_of_words=list(array)
        list_of_indices_of_apostrophy = []
        # Updating list_of_indices_of_apostrophy
        # print('array',array)
        length = len(array)
        # print('length', length)
        count = 0
        word = ""
        while count < length:
            # Checking '‘' and "'" at the Beginning position of the word
            # print('count',count)
            if (
                array[count][0] == "‘"
                or array[count][0] == "\u0027"
                or array[count][0] == "\uff07"
            ):
                # print('found at index:',count)
                list_of_indices_of_apostrophy.append(count)
            count = count + 1
        # print('array[2]',array[2][-1])
        # Picking location of apostrophy and removing them
        for a in list_of_indices_of_apostrophy:
            # Picking words with apostrophy
            word = array[a]
            count = 0
            new_word = []
            while count < len(word) - 1:
                new_word.append(word[count + 1])
                count = count + 1
            new_word = "".join(new_word)
            # print('worda: ',word)
            # print('new word: ',new_word)
            # Removing word with apostrophy
            array.pop(a)
            # Inserting word without apostrophy
            array.insert(a, new_word)

        # print(' End of remove_beginning_apostrophy')
        return array

    def remove_end_apostrophy(array):
        # print(' Start of remove_end_apostrophy')
        # Updating list_of_indices_of_apostrophy
        # print('array',array)
        # list_of_words=list(array)
        list_of_indices_of_apostrophy = []
        # Updating list_of_indices_of_apostrophy
        # print('array',array)
        length = len(array)
        # print('length',length)
        count = 0
        word = ""
        while count < length:
            # Checking '’' at the last position of the word
            if (
                array[count][-1] == "\u0027"
                or array[count][-1] == "\u2019"
                or array[count][-1] == "\u02BC"
                or array[count][-1] == "\u055A"
                or array[count][-1] == "\uFF07"
            ):
                # print('found at index:',count)
                list_of_indices_of_apostrophy.append(count)
            count = count + 1
        # print('array[2]',array[2][-1])
        # Picking location of apostrophy and removing them
        for a in list_of_indices_of_apostrophy:
            # Picking words with apostrophy
            word = array[a]
            count = 0
            new_word = []
            while count < len(word) - 1:
                new_word.append(word[count])
                count = count + 1
            new_word = "".join(new_word)
            # print('worda: ',word)
            # print('new word: ',new_word)
            # Removing word with apostrophy
            array.pop(a)
            # Inserting word without apostrophy
            array.insert(a, new_word)

        # print(' End of remove_end_apostrophy')
        return array

    def remove_main_punctuation(text):
        # print(' Start of remove_main_punctuation')
        # print('text: ',text)
        text = text.replace("?", "")
        text = text.replace("!", "")
        text = text.replace(",", "")
        text = text.replace(".", "")
        text = text.replace("*", "")
        text = text.replace(":", "")
        text = text.replace(";", "")
        text = text.replace("%", "")
        text = text.replace("—", "")
        # Updated from version 7
        # Eg. 'family-owned business' will be converted to 'family owned business'.
        # This modification helps to compare word-to-word of user's
        # text wit that of the output of Azure Real Time Speech to Text
        text = text.replace("-", " ")
        # Added on 8-Dec-2024
        # Removing another type of dash Mark –
        text = text.replace("\u2013", "")
        # Removing Quotation Mark "
        text = text.replace("\u0022", "")
        # Removing Modifier Letter Double Apostrophe ˮ
        text = text.replace("\u02EE", "")
        # Removing Left Double Quotation Mark “
        text = text.replace("\u201C", "")
        # Removing Right Double Quotation Mark ”
        text = text.replace("\u201D", "")
        # Removing Reversed Prime ‵
        text = text.replace("\u2035", "")
        # Removing Single High-Reversed-9 Quotation Mark ‛
        text = text.replace("\u201B", "")
        # Removing Left Single Quotation Mark ‘
        text = text.replace("\u2018", "")
        # Added on 8-Dec-2024.
        # Removing 3-dots …
        text = text.replace("\u2026", "")
        # Removing 3-dots …
        text = text.replace("\u2026", "")
        # print('text: ',text)
        # Updated from version7
        # Eg. Creating exceptions for (I'm good) or (Iߴm good).
        # text=text.replace("'","")
        # text=text.replace("ߴ","")
        # print(' End of remove_main_punctuation')
        return text

    def handle_homophones(text):
        # if the words are subset of each other, replace bigger
        # word with smaller length_of_boundaries_of_u_words_in_array1
        # Eg. text=text.replace("wrap","rap") is correct
        # text=text.replace("rap","wrap") is wrong
        # Remove ' from words because when this function is run,
        # the algorithm would already have removed '

        #  Added on 26-Jun-2023
        text = text.replace("robbins", "robins")
        text = text.replace("center", "centre")
        text = text.replace(" mane ", " main ")
        text = text.replace("marvellous", "marvelous")
        text = text.replace("gold stick", "goldstick")
        text = text.replace("traveled", "travelled")
        text = text.replace("traveler", "traveller")
        text = text.replace("traveling", "travelling")
        text = text.replace("marveled", "marvelled")
        text = text.replace("tranquill", "tranquil")
        text = text.replace("late comer", "latecomer")
        text = text.replace("key chain", "keychain")
        # text=text.replace(" wail "," veil ")
        text = text.replace(" primetime ", " prime time ")
        text = text.replace("fervor", "fervour")
        text = text.replace("harbor", "harbour")
        text = text.replace("jewelry", "jewellery")
        text = text.replace("realize", "realise")
        text = text.replace("fulfill", "fulfil")
        text = text.replace("specs", "specks")
        text = text.replace("offense", "offence")
        text = text.replace("peddler", "pedlar")
        text = text.replace("pretense", "pretence")
        #  Added on 26-Jun-2023
        text = text.replace("absorbed idly", "absorbedly")

        #  Added on 1-Jun-2023
        text = text.replace("s way", "s sway")

        #  Added on 13-May-2023
        text = text.replace(" are ", " or ")
        #  Added on 14-May-2023. 'When day broke' is recognised as 'When they broke' by Azure.
        text = text.replace(" they ", " day ")

        text = text.replace("around", "round")
        text = text.replace("bare", "bear")
        # Commenting below line and introducing in the split section
        # text=text.replace("bud","bird")
        text = text.replace("bye", "by")
        text = text.replace("buy", "by")
        # Added on 09-Apr-2023
        # This is specific for sentence having the the word 'bows' in it.
        text = text.replace("bows", "boars")
        # Added on 19-May-2023
        text = text.replace("causeway", "cause")

        text = text.replace("cease", "seize")
        text = text.replace("dessert", "desert")
        text = text.replace("disk", "disc")
        text = text.replace("emily", "emilie")
        # text=text.replace("eight","ate")
        text = text.replace("eyes", "ice")

        # Added on 28-Apr-2023
        text = text.replace("falls", "false")
        # Added on 09-Apr-2023
        text = text.replace("fears", "fierce")

        text = text.replace("fox", "folks")
        text = text.replace("frock", "frog")
        # Before 2 lines should be used together. Because 3 words have same sound
        # Added on 27-Mar-2023
        text = text.replace("hour", "are")
        # text=text.replace("are","our")
        # modifying on 21-Nov-2024
        text = text.replace(" are", " our")
        # Added on 09-Apr-2023
        text = text.replace("hoes", "hoarse")

        text = text.replace("knew", "new")
        text = text.replace("know", "no")
        text = text.replace("knot", "not")
        text = text.replace("i'm", "um")
        text = text.replace("i'm", "em")
        text = text.replace("jessie", "jesse")
        text = text.replace("joey", "joy")
        text = text.replace("jiraffe", "giraffe")
        # Added on 14-Apr-2023
        text = text.replace(" lace ", " laze ")

        text = text.replace("lily", "lillie")
        text = text.replace("lieutenant", "leftenant")
        text = text.replace("loud", "loved")
        text = text.replace("meyer", "maya")
        text = text.replace("mettle", "metal")
        text = text.replace("minck", "mink")
        text = text.replace("norah", "nora")
        text = text.replace("ohh", "oh")
        text = text.replace("okay", "ok")

        # Interchanged the word in the below line on 2-Apr-2023
        text = text.replace("once", "ones")

        text = text.replace("off", "of")
        text = text.replace("organis", "organiz")
        text = text.replace("paws", "pause")
        text = text.replace("piony", "peony")
        text = text.replace("piqued", "peaked")
        text = text.replace("pique", "peak")
        text = text.replace("pitcher", "picture")
        # Added on 9-Apr-2023
        text = text.replace("plane", "plain")

        text = text.replace("por", "pour")
        # Corrected on 9-Apr-2023
        text = text.replace("practise ", "practice ")
        # Added on 9-Apr-2023
        text = text.replace("practis", "practic")

        # To handle prince's and princes
        text = text.replace("princess", "princes")
        text = text.replace("proofs", "proves")
        text = text.replace("pulleys", "police")
        text = text.replace("reed", "read")
        text = text.replace("rose", "rows")
        text = text.replace("reign", "rain")

        # Added 21-May-2023
        text = text.replace("they're", "their")
        # Added on 28-Apr-2023
        text = text.replace("tears", "tiers")

        text = text.replace("too", "two")
        text = text.replace("to", "two")
        text = text.replace("towered", "toward")
        text = text.replace("transience", "transients")
        # Added on 26-Mar-2023
        text = text.replace("sale", "sail")

        text = text.replace("sideline", "side line")
        text = text.replace("steal", "steel")
        text = text.replace("sewing", "suing")
        text = text.replace("some", "sum")

        # Added on 9-Apr-2023
        text = text.replace("sore", "sour")

        text = text.replace("wants", "once")
        text = text.replace("williams's", "william's")
        text = text.replace("weight", "wait")
        text = text.replace("worm", "warm")
        text = text.replace("wrap", "rap")
        text = text.replace("wrought", "rot")
        # Added 27-Apr-2023
        text = text.replace("word rape", "word drape")
        # Added 13-May-2023
        text = text.replace("sees ", "seize ")
        text = text.replace("see s", "seize s")
        # Added 21-Nov-2024. "you're" ,"your" are homophones.
        text = text.replace("you're ", "your ")
        # Added 8-Dec-2024. Azure shows 'Ankita'
        text = text.replace("ankita", "ankitha")
        text = text.replace("sharadi", "sharadhi")
        text = text.replace("ankita", "ankitha")
        text = text.replace("sudhama", "sudama")
        text = text.replace("slokas ", "shlokas ")
        text = text.replace("dwarka", "dwaraka")
        text = text.replace("amu ", "ammu ")
        text = text.replace("amu's ", "ammu's ")
        text = text.replace(" karen ", " kiran ")
        text = text.replace("hide and seek", "hide n seek")
        text = text.replace("yudhishtira", "yudhishthira")
        text = text.replace(" walter ", " vaulter ")
        # Azure mistakenly shows "t's" for "tease"
        text = text.replace(" t's", " tease")
        text = text.replace("freddie", "freddy")
        text = text.replace("worley", "whirly")
        text = text.replace("grebel", "greeble")
        text = text.replace("greble", "greeble")
        text = text.replace("gable", "greeble")
        text = text.replace("gribble", "greeble")
        text = text.replace("so jasper", "sir jasper")
        text = text.replace("jasper doug", "jasper dug")
        return text

    def standardize_single_quotation_mark(text):
        # This function prevents error when 2 texts use different unicode characters for the same character
        # Eg. Original text font come from Django admin panel which uses ’ for single right quotation mark(\u2019).
        # User text come from Azure which uses ' for single right quotation(\u0027)
        # When we compare it’s and it's, the code recognises them as different words. Therefore the current function
        # standardises and converts single right quotation mark into ' for both text and then allows other fucntions
        # to work smoothly.
        # print(' Start of standardize_single_quotation_mark')
        text = text.replace("’", "'")
        return text

    def convert_short_forms_to_full_forms(text):
        # This function converts title in short form to full form
        # Eg. Mr. becomes mister
        # The algorithm can recognise Mr. as mister and vice versa.
        # Therfore it is necessary to equalise them before comparing
        # Converting happens for both original text and user text
        # Disadvantage: There should a space after the title. Eg. Mr. John, Dr. William
        # Dr.John is wrong
        # print(' Start of convert_short_forms_to_full_forms')
        text = text.replace("Mr.", "mister")
        text = text.replace("Mrs.", "missus")
        text = text.replace("Ms.", "miss")
        text = text.replace("Dr.", "doctor")
        # shifted the below line to homophones section handle 'saint' and 'street'
        # text=text.replace("St.","saint")
        text = text.replace("Prof.", "professor")
        text = text.replace("Rd.", "road")
        # Sometimes Azure gives output without dot character. Eg. Mr William
        text = text.replace("Mr ", "mister ")
        text = text.replace("Mrs ", "missus ")
        text = text.replace("Ms ", "miss ")
        text = text.replace("Dr ", "doctor ")
        text = text.replace("St ", "saint ")
        text = text.replace("Prof ", "professor ")
        text = text.replace("Rd ", "road ")
        # Sometimes Azure recognises ‘east’ as ‘E’. Added on 2-Feb-2023
        text = text.replace(" E ", " east ")
        text = text.replace(" E.", " east.")
        return text

    def replacing_apostrophe_s_to_just_s(text):
        # This function converts 's to s
        # Eg. child's becomes childs
        # The sounds of both word are same. Therfore it is diffcult for algorithm to
        # correctly recognise the word unless the context is strong.
        # Replacing happens for both texts
        # If original text has child's ,    user text has child, or vice versa, the one
        #  with child's will have childs.
        # Then comparison happens smoothly in the next functions.
        # Disadvantage: Words like she's becomes shes, he's becomes hes. This may hinder
        #  future modifications on these words
        # print(' Start of replacing_apostrophe_s_to_just_s')
        text = text.replace("'s", "s")
        return text

    def split_or_join_words(a, b):
        # Azure may sometimes recognise 'onto' as 'on to' and vice versa. This may give false +ve errors.
        # This function splits 'onto' to 'on to' or joins 'on to' to 'onto'
        # depending on what is present in original text.
        # Eg. Before function call: user_string="look down on to the earth ", orig_string="look down onto the earth "
        # After function call: user_string="look down onto the earth ", orig_string="look down onto the earth "
        # The function works for the following words: onto, on to, into, in to
        # a = user text
        # b = original text
        # print('start of split_or_join_words')

        start1 = time.time()
        # print('start time1: ',start1)

        # Added on 26-Jun-2023. The below lines handle errors which are connected with 2 consecutive words.
        # Try to create a code which will work for other similar words
        if ("a tall") in b:
            a = a.replace("at all", "a tall")
        if ("s tumbled") in b:
            a = a.replace("stumbled", "tumbled")
        if ("se sport") in b:
            a = a.replace("se port", "se sport")
        if ("s team") in b:
            a = a.replace(" steam", "s team")
            # edited bby Karthik on 17-Nov-2024
        if ("by it") in b:
            a = a.replace(" bite", " by it")
        if ("or edge") in b:
            a = a.replace("orange", "or edge")
        if ("timmy") in b:
            a = a.replace("jimmy", "timmy")
        if ("defying") in b:
            a = a.replace("define", "defying")
        if (" coat") in b:
            a = a.replace(" court", " coat")
        if (" vines") in b:
            a = a.replace(" wines", " vines")
        if (" threw ") in b:
            a = a.replace(" through ", " threw ")

        if ("decay") in b:
            a = a.replace(" dk ", " decay ")
        if ("ledge") in b:
            a = a.replace(" lege ", " ledge ")
        if ("mortify") in b:
            a = a.replace("mortified d", "mortify d")
            a = a.replace("modify", "mortify")
            a = a.replace("modification", "mortification")
        if ("motifs") in b:
            a = a.replace("motives", "motifs")
        if ("eye and") in b:
            a = a.replace("iron", "eye and")
        if ("wants") in b:
            a = a.replace("once", "wants")
        if ("peek") in b:
            a = a.replace("speak", "peek")
        if ("company's") in b:
            a = a.replace("companies", "company's")

        #  Added on 26-Jun-2023
        if ("leftover") in b:
            a = a.replace("left over", "leftover")
        if ("left over") in b:
            a = a.replace("leftover", "left over")
        if ("cereal") in b:
            a = a.replace("serial", "cereal")
        if ("worked") in b:
            a = a.replace("walked", "worked")
        if (" up ") in b:
            a = a.replace(" u ", " up ")
        if (" wax ") in b:
            a = a.replace(" vax ", " wax ")
        if (" world ") in b:
            a = a.replace(" word ", " world ")

        #  Added on 24-Jun-2023
        if (" lead ") in b:
            a = a.replace(" led ", " lead ")
        if (" ate ") in b:
            a = a.replace(" eight ", " ate ")

        # Updated on 26-Jun-2023
        if (" hear ") in b:
            a = a.replace(" here", " hear")
            # The below line is added to counter the above line
            a = a.replace(" in hear", " in here")
        if (" hear") in b:
            a = a.replace(" here", " hear")

        if (" onto ") in b:
            a = a.replace(" on to ", " onto ")
            # print("Converted 'on to'  to 'onto'")
        # print('text1: ',a)
        # print('text2: ',b)

        if (" on to ") in b:
            a = a.replace(" onto ", " on to ")
            # print("Converted 'onto'  to 'on to'")
        # print('text1: ',a)
        # print('text2: ',b)

        if (" into ") in b:
            a = a.replace(" in to ", " into ")
            # print("Converted 'in to'  to 'into'")
        # print('text1: ',a)
        # print('text2: ',b)

        # Caution: The below code cause problem if the same content has both 'in to' and 'into'
        if (" in to ") in b:
            a = a.replace(" into ", " in to ")
            # print("Converted 'into'  to 'in to'")
        # print('text1: ',a)
        # print('text2: ',b)

        # In user text, 'overtime' is converted to 'over time'. Added on 10-Jan-2023
        if ("over time") in b:
            a = a.replace("overtime", "over time")
            # print("Converted 'over time'  to 'overtime'")
        # print('text1: ',a)
        # print('text2: ',b)

        # Added section on 'any time' on 16-Jan-2023
        if (" anytime") in b:
            a = a.replace(" any time", " anytime")
            # print("Converted 'on to'  to 'onto'")
        if ("upon") in b:
            a = a.replace("up on", "upon")

        if (" any time") in b:
            a = a.replace(" anytime", " any time")
            # print("Converted 'onto'  to 'on to'")
        # print('text1: ',a)
        # print('text2: ',b)

        # Added on 02-Feb-2023
        if ("burn out") in b:
            a = a.replace("burnout", "burn out")
        # print("Converted 'onto'  to 'on to'")
        # print('text1: ',a)
        # print('text2: ',b)
        # Added on 08-Dec-2024. Azure mistakenly identifies 'high' as 'hi'
        if ("high ") in b:
            a = a.replace("hi ", "high ")
        if (" thee ") in b:
            a = a.replace(" the down ", " thee down ")
            a = a.replace(" master the ", " master thee ")
        if (" thee") in b:
            a = a.replace(" also the", " also thee")
            a = a.replace(" to the", " to thee")
        if (" write ") in b:
            a = a.replace(" right ", " write ")
        if (" today ") in b:
            a = a.replace(" to day ", " today ")
        if (" knows ") in b:
            a = a.replace(" nose", " knows")
        if (" mia") in b:
            a = a.replace(" miya", " mia")
        if ("maqbool") in b:
            a = a.replace("magbool", "maqbool")
            a = a.replace("magbul", "maqbool")
            a = a.replace("makbul", "maqbool")
            a = a.replace("mak bhool", "maqbool")
        if (" maths ") in b:
            a = a.replace(" math ", " maths ")
        if (" bhandan") in b:
            a = a.replace(" bandhan", " bhandan")
        if (" bandhan") in b:
            a = a.replace(" bhandan", " bandhan")
        if (" rakhi") in b:
            a = a.replace(" rocky", " rakhi")
        if (" cocks ") in b:
            a = a.replace(" ***** ", " cocks ")
            a = a.replace(" cox ", " cocks ")
            a = a.replace(" mourn ", " morn ")
            a = a.replace(" mourned ", " morn ")
        if (" cock.") in b:
            a = a.replace("****", "cock")
        if (" bat.") in b:
            a = a.replace("****", " bat")
        if ("tail!") in b:
            a = a.replace(" tale", "tail")
        if ("beena") in b:
            a = a.replace("bina", "beena")
        if ("zoheb") in b:
            a = a.replace("zohib", "zoheb")
        if (" coach ") in b:
            a = a.replace(" couch ", " coach ")
        if (" stump ") in b:
            a = a.replace(" stop ", " stump ")
        if (" peda,") in b:
            a = a.replace(" pada,", " peda,")
        if (" bai ") in b:
            a = a.replace(" bay ", " bai ")
        if ("10 october") in b:
            a = a.replace("10th october", "10 october")
        if ("who'll") in b:
            a = a.replace("who will", "who'll")
        if (" alms ") in b:
            a = a.replace(" arms ", " alms ")
        if (" abound") in b:
            a = a.replace("are bound", "abound")
        if (" girds ") in b:
            a = a.replace(" gourds ", " girds ")
        if (" amaze") in b:
            a = a.replace("a maze", " amaze")
        if (" tamarinds ") in b:
            a = a.replace("tamarins", "tamarinds")
        # changed the below line. it as previously replacing 'over'. it is now replacing 'ore'
        if (" o'er ") in b:
            a = a.replace(" ore ", " o'er ")
        if (" pools the seemuls ") in b:
            a = a.replace("pools", "pools the seemuls")
        if ("extreme south") in b:
            a = a.replace("extreme s", "extreme south")
        if (" o ") in b:
            a = a.replace("oh", "o")
        if (" oh ") in b:
            a = a.replace(" o ", " oh ")
        if ("o, young") in b:
            a = a.replace("oh, young", "o, young")
            a = a.replace("oh young", "o young")
        if ("spring- time") in b:
            a = a.replace("springtime", "spring time")
        if ("ear- rings") in b:
            a = a.replace("earrings", "ear- rings")
        if (" worn ") in b:
            a = a.replace(" won ", " worn ")
        if ("may be") in b:
            a = a.replace("maybe", "may be")
        if ("uttanka") in b:
            a = a.replace("uthanka", "uttanka")
        if ("uttanka") in b:
            a = a.replace("uthanga", "uttanka")
        if ("uttanka") in b:
            a = a.replace("othanka", "uttanka")
        if ("doubted") in b:
            a = a.replace("doubt it", "doubted")
        if ("gopalnath") in b:
            a = a.replace("gopalanath", "gopalnath")
        if ("january 23") in b:
            a = a.replace("january 23rd", "january 23")
        if ("december 25") in b:
            a = a.replace("december 25th", "december 25")
        if ("broadminded") in b:
            a = a.replace("broad minded", "broadminded")
        if ("for ever") in b:
            a = a.replace("forever", "for ever")
        if ("seller") in b:
            a = a.replace("cellar", "seller")
        if (" pounds ") in b:
            a = a.replace(" lbs ", " pounds ")
        if (" pillage ") in b:
            a = a.replace(" village ", " pillage ")
        if (" kneading- ") in b:
            a = a.replace(" needing ", " kneading- ")
        if ("everyday") in b:
            a = a.replace("every day", "everyday")
        if ("every day") in b:
            a = a.replace("everyday", "every day")
        if (" every one ") in b:
            a = a.replace(" everyone ", " every one ")
        if (" wield ") in b:
            a = a.replace(" wheeled ", " wield ")
        if (" nursling ") in b:
            a = a.replace(" nursing ", " nursling ")
        if (" yon ") in b:
            a = a.replace(" yawn ", " yon ")
        if ("unhonour'd") in b:
            a = a.replace("unhonored", "unhonour'd")
        if (" blossom'd ") in b:
            a = a.replace(" blossomed ", " blossom'd ")
        if (" furze ") in b:
            a = a.replace(" furs", " furze")
        if (" skill'd ") in b:
            a = a.replace(" skilled ", " skill'd ")
        if (" boding ") in b:
            a = a.replace(" boarding ", " boding ")
        if (" learn'd ") in b:
            a = a.replace(" laerned ", " learn'd ")
        if (" face") in b:
            a = a.replace(" phase", " face")
        if (" laugh'd ") in b:
            a = a.replace(" laughed ", " laugh'd ")
        if (" convey'd ") in b:
            a = a.replace(" conveyed ", " convey'd ")
        if (" frown'd ") in b:
            a = a.replace(" frowned ", " frown'd ")
        if (" declar'd ") in b:
            a = a.replace(" declared ", " declar'd ")
        if (" outstrech'd ") in b:
            a = a.replace(" outstretched ", " outstrech'd ")
        if (" leech'd ") in b:
            a = a.replace(" leeched ", " leech'd ")
            a = a.replace(" leached ", " leech'd ")
        if (" e'en ") in b:
            a = a.replace(" even ", " e'en ")
        if (" own'd ") in b:
            a = a.replace(" owned ", " own'd ")
        if (" vanquish'd ") in b:
            a = a.replace(" vanquished ", " vanquish'd ")
        if (" thund'ring ") in b:
            a = a.replace(" thundering ", " thund'ring ")
        if (" rang'd ") in b:
            a = a.replace(" ranged ", " rang'd ")
        if (" gaz'd") in b:
            a = a.replace(" gazed", " gaz'd")
        if (" whose ") in b:
            a = a.replace(" who's", " whose ")
        if (" untied") in b:
            a = a.replace(" united", " untied")
        if (" anemones ") in b:
            a = a.replace(" and moons ", " anemones ")
        if (" merry ") in b:
            a = a.replace(" mary ", " merry ")
        if (" grace ") in b:
            a = a.replace(" gray's ", " grace ")
        if (" siva") in b:
            a = a.replace(" shiva", " siva")
        if (" knight ") in b:
            a = a.replace(" night ", " knight ")
        if (" unarm'd ") in b:
            a = a.replace(" unarmed", " unarm'd")
        if (" solway") in b:
            a = a.replace(" soul way", " solway")
        if (" tide ") in b:
            a = a.replace(" tied ", " tide ")
        if (" kiss'd ") in b:
            a = a.replace(" kissed ", " kiss'd ")
        if (" quaff'd ") in b:
            a = a.replace(" quaffed ", " quaff'd ")
        if (" look'd ") in b:
            a = a.replace(" looked ", " look'd ")
        if (" whisper'd") in b:
            a = a.replace(" whispered", " whisper'd")
        if (" match'd ") in b:
            a = a.replace(" matched ", " match'd ")
        if (" reach'd ") in b:
            a = a.replace(" reached ", " reach'd ")
        if (" water'd ") in b:
            a = a.replace(" watered ", " water'd ")
        if (" outstretch'd ") in b:
            a = a.replace(" outstretched ", " outstretch'd ")
        if (" veil'd ") in b:
            a = a.replace(" veiled ", " veil'd ")
        if (" ruin'd ") in b:
            a = a.replace(" ruined ", " ruin'd ")
        if (" leach'd ") in b:
            a = a.replace(" leached ", " leach'd ")
        if (" woo'd ") in b:
            a = a.replace(" wooed ", " woo'd ")
        if (" veil ") in b:
            a = a.replace(" wail ", " veil ")
        if ("whale") in b:
            a = a.replace("veil", "whale")
        if (" found") in b:
            a = a.replace(" lb", " found")
        if ("lochinvar") in b:
            a = a.replace("lockinvar", "lochinvar")
            a = a.replace("lockin war", "lochinvar")
            a = a.replace("lockinwar", "lochinvar")
            a = a.replace("lokhinwar", "lochinvar")
        if (" a hall ") in b:
            a = a.replace(" ahaul ", " a hall ")
        if (" croupe ") in b:
            a = a.replace(" croup", " croupe")
            a = a.replace(" group", " croupe")
        if (" wiles") in b:
            a = a.replace(" vials", " wiles")
        if (" berth ") in b:
            a = a.replace(" birth ", " berth ")
        if (" decree ") in b:
            a = a.replace(" degree ", " decree ")
        if (" excepting ") in b:
            a = a.replace(" accepting ", " excepting ")
        if ("pierre") in b:
            a = a.replace("peer", "pierre")
            a = a.replace("pear", "pierre")
            a = a.replace("pair", "pierre")
            a = a.replace("bayer", "pierre")
        if ("gaultier") in b:
            a = a.replace("goltier", "gaultier")
        if (" jean") in b:
            a = a.replace(" gene", " jean")
        if ("mayst") in b:
            a = a.replace("mayest", "mayst")
            a = a.replace("maced", "mayst")
        if (" bare ") in b:
            a = a.replace(" bear ", " bare")
        if (" fadeth ") in b:
            a = a.replace(" faded ", " fadeth ")
        if (" see'st ") in b:
            a = a.replace(" seized ", " see'st ")
        if (" revere") in b:
            a = a.replace(" river", " revere")
        if (" ere birth's ") in b:
            a = a.replace(" airbus ", " ere birth's ")
            a = a.replace(" air births ", " ere birth's ")
        if ("timewell") in b:
            a = a.replace("time well", "timewell")
            a = a.replace("time will", "timewell")
            a = a.replace("time. well", "timewell")
            a = a.replace("time, well", "timewell")
        if ("blue bird") in b:
            a = a.replace("bluebird", "blue bird")
        if ("nova starfield") in b:
            a = a.replace("staffy", "starfield")
            a = a.replace("novastar field", "nova starfield")
            a = a.replace("star field", "starfield")
        # updated on 3rd apr 2025
        # if(("lila")in b):
        #     a=a.replace("leela","lila")
        if ("leela") in b:
            a = a.replace("lila", "leela")
        if ("cyan") in b:
            a = a.replace("sign", "cyan")
        if ("purred") in b:
            a = a.replace("perd", "purred")
        if ("wally wobble") in b:
            a = a.replace("volleyball", "wally wobble")
        if ("wally") in b:
            a = a.replace("volley", "wally")
        if ("lilly") in b:
            a = a.replace("lily", "lilly")
        if ("theo") in b:
            a = a.replace("thio", "theo")
        if ("race track") in b:
            a = a.replace("racetrack", "race track")
        if ("lunchbox") in b:
            a = a.replace("lunch box", "lunchbox")
        if ("braking") in b:
            a = a.replace("breaking", "braking")
        if ("knew") in b:
            a = a.replace("new", "knew")
        # Added on 5-Dec-2022real
        # Azure gives both split words and joined words as output. So it's better to handle both types
        # 'bride groom' in user text gets converted to 'bridegroom'.
        # Note that original text should use 'bridegroom'
        # a = user text
        # b = original text
        a = a.replace("bride groom", "bridegroom")
        a = a.replace("school room", "schoolroom")
        a = a.replace("good bye", "goodbye")
        # a=a.replace("any time","anytime")-----> this would interfere with 'many times'. Hence we commented
        # a=a.replace(" any time"," anytime")-----> original text needs to have 'any time'. Hence removed from here.
        a = a.replace("forever more", "forevermore")
        a = a.replace("hit her to", "hitherto")
        a = a.replace("wash stand", "washstand")
        a = a.replace("waterfalling", "water falling")
        # Added on 26-Mar-2023
        a = a.replace("bird house", "birdhouse")
        # Added on 02-Apr-2023
        a = a.replace("knock out", "knockout")
        a = a.replace("fellow men", "fellowmen")
        a = a.replace("mohanlal", "mohan lal")
        a = a.replace("meena", "mina")
        # The order of below 3 lines matter
        a = a.replace("aaroni", "aruni")
        a = a.replace("aroni", "aruni")
        a = a.replace("aaron", "arun")
        a = a.replace("vasant", "vasanth")
        a = a.replace(" devaraya", " deva raya")
        a = a.replace(" humpy", " hampi")
        a = a.replace("tungabhatra", "tungabhadra")
        a = a.replace("saraswati", "saraswathi")
        a = a.replace("srinivasanayaka", "srinivasa nayaka")
        a = a.replace("angler fish", "anglerfish")
        a = a.replace("basavanagudi", "basavangudi")
        a = a.replace("cumblae", "kumble")
        a = a.replace("padma sri", "padmashree")
        a = a.replace("chetna", "chetana")
        a = a.replace("3,000,000", "three million")
        a = a.replace("oh mother", "o mother")
        a = a.replace("centimeters", "cms")
        a = a.replace("kilometre", "km")
        a = a.replace("kilometres", "kms")
        # commented on 16-Dec-2024 during testing grade 6 content
        # a=a.replace("learned","learnt")
        a = a.replace("malla sarja", "mallasarja")
        a = a.replace("carly", "kali")
        a = a.replace("bubble gum", "bubblegum ")
        a = a.replace("dust cloth", "dustcloth ")
        a = a.replace("dust pan", "dustpan")
        a = a.replace("santosh", "santhosh")
        a = a.replace("sukhna", "suguna")
        a = a.replace("etcetera", "etc")
        a = a.replace("adhirata", "adiratha")
        a = a.replace("water tight", "watertight")
        a = a.replace("shama", "shyama")
        a = a.replace("kamalabadi", "kamala bai")
        a = a.replace("lowlands", "low lands")
        a = a.replace("highlands", "high lands")
        a = a.replace("seacoast", "sea coast.")
        a = a.replace("scarlett", "scarlet")
        a = a.replace("khatak", "cuttack")
        a = a.replace(" hado ", " haddo ")
        a = a.replace("amrita prabha", "amritaprabha")
        a = a.replace("megha vahana", "meghavahana")
        a = a.replace("dothies", "dhotis")
        a = a.replace("alibaug", "alibaugh")
        a = a.replace("alibaughh", "alibaugh")
        a = a.replace("bunbir", "banbir")
        a = a.replace("#", "no.")
        a = a.replace("northbound", "north- bound")
        a = a.replace("under foot", "underfoot")
        a = a.replace("kilometers", "km")
        a = a.replace("southwest", "south west")
        a = a.replace("shoreline", "shore line")
        a = a.replace("cherubings", "chirrupings")
        a = a.replace("corn field", "cornfield")
        a = a.replace("mid-day", "midday")
        a = a.replace("bow strings", "bowstrings")
        a = a.replace("liftman", "lift man")
        a = a.replace("shoeless", "shoelace")
        a = a.replace("dullapagowda", "dhulappagouda")
        a = a.replace("vandaan", "van daan")
        a = a.replace("francs", "franks")
        a = a.replace("horseshoes", "horse shoes")
        a = a.replace("battlefield", "battle field")
        a = a.replace("lifestyles", "life styles")
        a = a.replace("anneliese", "annelies")
        a = a.replace("fields men", "fieldsmen")

        # Updated on 26-Jun-2023
        a = a.replace("new found ", "newfound ")
        # Added on 09-Apr-2023
        # a=a.replace("insight","in sight")
        a = a.replace(" 500 ", " five hundred ")
        # A space is added in " mph" to take care of 'emphasize'
        a = a.replace(" mph", " miles per hour")

        # a = user text
        # b = original text
        a = a.replace("endpoint", "end point")
        a = a.replace("mockup", "mock up")
        a = a.replace("preproduction", "pre production")
        a = a.replace("nonverbally", "non verbally")
        # Added on 14-Apr-2023
        a = a.replace("breakdown", "break down")
        a = a.replace("rundown", "run down")
        # Added on 28-Apr-2023
        a = a.replace("clearview", "clear view")
        # Added 11-May-2023
        a = a.replace("word play", "wordplay")
        #  Added 05-Dec-2024 to accomodate
        a = a.replace(":00", " o'clock")
        #  Added 08-Dec-2024 to accomodate
        a = a.replace("daddy's", "daddies")
        a = a.replace("mummy's", "mummies")
        a = a.replace("sadama ", "sudama ")
        a = a.replace("bread crumbs", "breadcrumbs")
        a = a.replace(" 20,000 ", " twenty thousand ")
        a = a.replace(" 20000 ", " twenty thousand ")
        a = a.replace(" 17 ", " seventeen ")
        a = a.replace("subhash ", "subhas ")
        a = a.replace("long legs", "longlegs")
        a = a.replace("alright", "all right")
        a = a.replace("mahabharat", "mahabharath")
        a = a.replace(" saree ", " sari ")
        # a=a.replace("punyakoti","punya koti")
        a = a.replace("eklavya", "ekalavya")
        a = a.replace("eka lavya", "ekalavya")
        a = a.replace("farris", "faris")
        a = a.replace("zishan", "zeeeshan")
        a = a.replace("timmakka", "thimmakka")
        a = a.replace("themmaka", "thimmakka")
        a = a.replace("timaka", "thimmakka")
        a = a.replace("the makkah", "thimmakka")
        a = a.replace("chakaya", "chikkaiah")
        a = a.replace("raheem", "rahim")
        a = a.replace("dwarka nath", "dwarakanath")
        a = a.replace("shantaram", "shantharam")
        a = a.replace("a-z", "a to z")
        a = a.replace("1a", "one a")
        a = a.replace("a2", "a two")
        a = a.replace("2a", "two a")
        a = a.replace("class four", "class iv")
        a = a.replace("class 4", "class iv")
        a = a.replace("class 6", "class vi")
        a = a.replace("class 11", "class xi")
        a = a.replace("class 12", "class xii")
        a = a.replace("mama packed", "mamma packed")
        a = a.replace(" eiden", " eden")
        a = a.replace("run ajit", "ranajith")
        a = a.replace("august 15th", "august 15")
        # The below line should replaced in the formula.
        a = a.replace("though serving", "those serving")
        a = a.replace("durwasa", "durvasa")
        a = a.replace("tour vasa", "durvasa")
        a = a.replace("durwasa", "durvasa")
        a = a.replace("hooves", "hoofs")
        a = a.replace("mug bull", "maqbool")
        a = a.replace("mugbul", "maqbool")
        a = a.replace("mark bull", "maqbool")
        a = a.replace(" ghatta", " ghata")
        a = a.replace("manek shaw", "manekshaw")
        a = a.replace("conjurer", "conjuror")
        # a=a.replace("verandah","veranda")   commented to handle reciprocity
        a = a.replace("gavai", "gawai")
        a = a.replace("putaraj", "puttaraj")
        a = a.replace("wagyakara.", "vaggeyakara")
        a = a.replace("railroad", "rail road")
        a = a.replace("stagecoach", "stage coach")
        a = a.replace("may bridge", "maybridge")
        a = a.replace("sea words", "seawards")
        a = a.replace("seashells", "sea shells")
        a = a.replace("wes&n", "west east south and north")
        a = a.replace("h&b", "h and b")
        a = a.replace("h and bi", "h and b i")
        a = a.replace("chanamma", "channamma")
        a = a.replace("dullapagowda", "dhulappagouda")
        a = a.replace("dhulappagouda", "dhulappagoda")
        a = a.replace("kakathi", "kakati")
        a = a.replace("hullikal", "hulikal")
        a = a.replace("close by", "closeby")
        a = a.replace("janaki nath", "janakinath")
        a = a.replace("unvarried", "unvaried")
        a = a.replace("YMU", "y m u")
        a = a.replace("hui", "hughie")
        a = a.replace("huey", "hughie")
        a = a.replace(" oreskin", " erskine")
        a = a.replace(" erskin ", " erskine ")
        a = a.replace("erskine", " erskine")
        a = a.replace("or skin", " erskine")
        a = a.replace("benji", "benjy")
        a = a.replace("noondaydreams", "noonday dreams")
        a = a.replace("quaku", "kwaku")
        a = a.replace("birdman", "bird man")
        a = a.replace("madwims.", "mad whims")
        a = a.replace("ariel", "aerial")
        a = a.replace("$0.60", "sixty cents")
        a = a.replace("$8", "eight dollars")
        a = a.replace("up reared", "upreared")
        a = a.replace("a breast", "abreast")

        # end1=time.time()
        # print('start time 1: ',start1)
        # print('end time 1: ',end1)
        # print('duration 1 split_or_join_words:',end1-start1)
        if ("street") in b:
            a = a.replace("st.", "street")
        if ("saint") in b:
            a = a.replace("st.", "saint")
        if (" suma:") in b:
            a = a.replace(" summa", " suma")
        if ("granpa") in b:
            a = a.replace("grandpa", "granpa")
        if (" cooed,") in b:
            a = a.replace("good", "cooed")
        if ("sameer") in b:
            a = a.replace("samir", "sameer")
        if (" dear ") in b:
            a = a.replace(" dear ", " deer ")
        if ("learned") in b:
            a = a.replace("learnt", "learned")
        if ("learnt") in b:
            a = a.replace("learned", "learnt")
        if (" great ") in b:
            a = a.replace(" grade ", " great ")
        if ("oh karna") in b:
            a = a.replace("o karna", "oh karna")
        if (" sun ") in b:
            a = a.replace(" son ", " sun ")
        if (" wren ") in b:
            a = a.replace(" red ", " wren ")
        if (" ant ") in b:
            a = a.replace(" aunt ", " ant ")
        if (" quoth ") in b:
            a = a.replace(" quote ", " quoth ")
        if (" cot ") in b:
            a = a.replace(" court ", " cot ")
        if (" all so ") in b:
            a = a.replace(" also ", " all so ")
        if (" bhai") in b:
            a = a.replace(" bye", " bhai")
        if (" subah") in b:
            a = a.replace(" subha", " subah")
            a = a.replace(" suba", " subah")
            a = a.replace(" subahh", " subah")
        if (" oars ") in b:
            a = a.replace(" hours ", " oars ")
        if (" sea saw ") in b:
            a = a.replace(" seesaw", " sea saw")
        if (" rowers,") in b:
            a = a.replace(" roars,", " rowers,")
        if ("amma,") in b:
            a = a.replace("emma,", "amma,")
        if (" dadi ") in b:
            a = a.replace(" daddy ", " dadi ")
        if (" morn ") in b:
            a = a.replace(" mourn ", " morn ")
            a = a.replace(" mourned ", " morn ")
        if (" stalks") in b:
            a = a.replace(" stocks", " stalks")
        if ("war ii") in b:
            a = a.replace("war 2", "war ii")
        if ("manekshaw") in b:
            a = a.replace("shaw", "manekshaw")
            a = a.replace("manekmanekshaw", "manekshaw")
        if ("ne'er") in b:
            a = a.replace("nere", "ne'er")
            a = a.replace("never", "ne'er")
        if ("burn'd") in b:
            a = a.replace("burned", "burn'd")
        if ("turn'd") in b:
            a = a.replace("turned", "turn'd")
        if ("consum'd") in b:
            a = a.replace("consumed", "consum'd")
        if ("nourish'd") in b:
            a = a.replace("nourished", "nourish'd")
        if ("perceiv'st") in b:
            a = a.replace("perceived", "perceiv'st")
        if ("pelf") in b:
            a = a.replace("pelvis", "pelf")
        if ("concentred") in b:
            a = a.replace("concentrate", "concentred")
        if ("vile dust") in b:
            a = a.replace("wild dust", "vile dust")
        if ("half way") in b:
            a = a.replace("halfway", "half way")
        if (" were ") in b:
            a = a.replace(" we're ", " were ")
        if (" sight-") in b:
            a = a.replace(" site ", " sight ")
        if (" era ") in b:
            a = a.replace(" error ", " era ")
        if (" ounce ") in b:
            a = a.replace(" oz ", " ounce ")
        if (" dhoti ") in b:
            a = a.replace(" 30 ", " dhoti ")
        if ("putta") in b:
            a = a.replace(" buddha", " putta")
        if (" puttayya ") in b:
            a = a.replace(" pattaya ", " puttayya ")
        if ("bird") in b:
            a = a.replace("bud", "bird")
        if ("hoofs") in b:
            a = a.replace("hooves", "hoofs")
        if ("hooves") in b:
            a = a.replace("hoofs", "hooves")
        if ("lures me") in b:
            a = a.replace("lose me", "lures me")
        if ("one of my vegetable") in b:
            a = a.replace("one of my vegetables", "one of my vegetable")
        if ("'twere") in b:
            a = a.replace("twer", "'twere")
        if ("twere") in b:
            a = a.replace("to her", "twere")
        if ("us cool") in b:
            a = a.replace("our school", "us cool")
        if (" no ") in b:
            a = a.replace(" number ", " no ")
        if (" eye could ") in b:
            a = a.replace(" i could ", " eye could ")
        if (" anon ") in b:
            a = a.replace(" a non ", " anon ")
        if (" paths ") in b:
            a = a.replace(" parts ", " paths ")
        if (" apart") in b:
            a = a.replace("a part", "apart")
        if ("mahmoud") in b:
            a = a.replace("mahmood", "mahmoud")
        if (" terai ") in b:
            a = a.replace(" tarai ", " terai ")
        if (" dehra") in b:
            a = a.replace(" dera", " dehra")
        if ("shyly") in b:
            a = a.replace("shayli", "shyly")
        if ("tate of") in b:
            a = a.replace("date of", "tate of")
        if ("rajam") in b:
            a = a.replace("rajan", "rajam")
        if ("acclaim") in b:
            a = a.replace("a claim", "acclaim")
        if (" pace ") in b:
            a = a.replace(" face ", " pace ")
        if (" foe ") in b:
            a = a.replace(" 4 ", " foe ")
            a = a.replace(" four ", " foe ")
        if (" bough") in b:
            a = a.replace(" bow", " bough")
        if (" foam ") in b:
            a = a.replace(" form ", " foam ")
        if (" ore- ") in b:
            a = a.replace(" or ", " ore- ")
        if (" swann") in b:
            a = a.replace(" swan", " swann")
        if ("wayne") in b:
            a = a.replace("vain", "wayne")
        if ("verandah ") in b:
            a = a.replace("veranda", "verandah")
        if ("veranda") in b:
            a = a.replace("verandah", "veranda")
        if ("sheru's") in b:
            a = a.replace("sherrow", "sheru")
        if ("nyame") in b:
            a = a.replace("the sky god", "nyame the sky god")
            a = a.replace("he went to", "he went to nyame")
        if ("mmoboro") in b:
            a = a.replace("borrow", "mmoboro")
            a = a.replace("ocebo", "osebo")
        if ("a half") in b:
            a = a.replace("1/2", "a half")
        if ("one half") in b:
            a = a.replace("1/2", "one half")
        if ("a third") in b:
            a = a.replace("1/3", "a third")
        if ("one third") in b:
            a = a.replace("1/3", "one third")
        if ("o nay") in b:
            a = a.replace("oh nei", "o nay")
            # The below lines handles the already converted 'oh' to 'o'
            a = a.replace("o nei", "o nay")
            a = a.replace("onay", "o nay")
            a = a.replace("onne", "o nay")
            a = a.replace("on ne", "o nay")
            a = a.replace("on northeast", "o nay")
            a = a.replace("one ne", "o nay")
        if ("haughty") in b:
            a = a.replace("hotty", "haughty")
        if ("way it") in b:
            a = a.replace("weight", "way it")
        if (" heir ") in b:
            a = a.replace(" her ", " heir ")
        if ("eschews ") in b:
            a = a.replace("is choose ", "eschews ")
        if ("eschews ") in b:
            a = a.replace("issues ", "eschews ")
        if (" wright ") in b:
            a = a.replace(" right", " wright")
        if (" mounds ") in b:
            a = a.replace(" amounts ", " mounds ")
        if (" wry ") in b:
            a = a.replace(" rye ", " wry ")
        if (" archery") in b:
            a = a.replace(" our cherry", " archery")
        if (" jahanara") in b:
            a = a.replace(" jahan ara", " jahanara")
        if (" trance") in b:
            a = a.replace(" trans", " trance")
        if (" enfolded ") in b:
            a = a.replace(" unfolded ", " enfolded ")
        # if((" dell")in b):
        #     a=a.replace(" del"," dell")
        if (" mistake, dell") in b:
            a = a.replace(" mistake del", " mistake dell")
            a = a.replace(" mistake, del", " mistake dell")
        if ("pasteur") in b:
            a = a.replace("pastor", "pasteur")
        if ("$1.87") in b:
            a = a.replace("one dollar and eighty seven cents", "$1.87")
        if ("one dollar and eighty seven cents") in b:
            a = a.replace("$1.87", "one dollar and eighty seven cents")
        if (" jim ") in b:
            a = a.replace(" gym ", " jim ")
        # Added on 6-Apr-2025
        # Azure mostly incorrectly recognises 'sped' as 'speed'
        # We are converting 'speed' to 'sped' in user text
        if (" sped ") in b:
            a = a.replace(" speed ", " sped ")

        # print(' end of split_or_join_words')
        return a, b

    def standardize_british_american_english(text):
        # This function prevents error when 2 texts use different spelling(Brit , American) for the same word
        # Eg. Original text may use British English
        # User text may have American English
        # When we compare colour and color, the code recognises them
        #  as different words. Therefore the current function
        # standardises and converts All type into British for both
        # text and then allows other functions
        # to work smoothly.
        # or to our-color to colour
        # In the future, we may implement ze to se- analyze to analyse
        # print(' Start of standardize_british_american_english')
        text = text.replace("behavior", "behaviour")
        text = text.replace("color", "colour")
        text = text.replace("endeavor", "endeavour")
        text = text.replace("flavor", "flavour")
        text = text.replace("favor", "favour")
        text = text.replace("gray", "grey")
        text = text.replace("humor", "humour")
        text = text.replace("honor", "honour")
        text = text.replace("labor", "labour")
        text = text.replace("neighbor", "neighbour")
        text = text.replace("rumor", "rumour")
        text = text.replace("theater", "theatre")
        text = text.replace("tumor", "tumour")
        # Added on 8-May-2023
        text = text.replace("demeanor", "demeanour")
        # Added on 8-Dec-2024
        text = text.replace(" realize ", " realise ")
        text = text.replace("realizing", "realising")
        text = text.replace("analyz", "analys")
        return text

    def convert_number_to_numeral(array):
        # This function converts number to numeral (1 to one) of user text only, but not original text.
        # This is because we are using only numerals in original text and not numbers.
        # print('Start of convert_number_to_numeral')
        start2 = time.time()
        a = array
        for i in range(len(a)):
            # print('a: ',a[i])
            if a[i] == "0":
                a[i] = "zero"
            if a[i] == "1":
                a[i] = "one"
            if a[i] == "2":
                a[i] = "two"
            if a[i] == "3":
                a[i] = "three"
            if a[i] == "4":
                a[i] = "four"
            if a[i] == "5":
                a[i] = "five"
            if a[i] == "6":
                a[i] = "six"
            if a[i] == "7":
                a[i] = "seven"
            if a[i] == "8":
                a[i] = "eight"
            if a[i] == "9":
                a[i] = "nine"
            if a[i] == "10":
                a[i] = "ten"
            if a[i] == "11":
                a[i] = "eleven"
            if a[i] == "12":
                a[i] = "twelve"
            if a[i] == "13":
                a[i] = "thirteen"
            if a[i] == "14":
                a[i] = "fourteen"
            if a[i] == "15":
                a[i] = "fifteen"
            if a[i] == "20":
                a[i] = "twenty"
            if a[i] == "30":
                a[i] = "thirty"
            if a[i] == "40":
                a[i] = "forty"
            if a[i] == "50":
                a[i] = "fifty"
            if a[i] == "60":
                a[i] = "sixty"
            if a[i] == "68":
                a[i] = "sixty eight"
            if a[i] == "100":
                a[i] = "hundred"
            if a[i] == "1000":
                a[i] = "thousand"
            if a[i] == "10000":
                a[i] = "ten thousand"
            if a[i] == "1st":
                a[i] = "first"
            if a[i] == "2nd":
                a[i] = "second"
            if a[i] == "3rd":
                a[i] = "third"
            if a[i] == "4th":
                a[i] = "fourth"
            if a[i] == "5th":
                a[i] = "fifth"
            if a[i] == "6th":
                a[i] = "sixth"
            if a[i] == "7th":
                a[i] = "seventh"
            if a[i] == "8th":
                a[i] = "eighth"
            if a[i] == "9th":
                a[i] = "ninth"
            if a[i] == "10th":
                a[i] = "tenth"
            if a[i] == "11th":
                a[i] = "eleventh"
            if a[i] == "12th":
                a[i] = "twelfth"
            if a[i] == "13th":
                a[i] = "thirteenth"
            if a[i] == "20th":
                a[i] = "twentieth"
            # For converting 1's to one's.
            # Eg. Original: understanding of one's own values
            # User: understanding of 1's own values
            if a[i] == "1s":
                a[i] = "ones"
            # Added on 28-Apr-2023
            if a[i] == "10s":
                a[i] = "tens"
            end2 = time.time()
        # print('duration2 convert_number_to_numeral:',end2-start2)
        return array

    def convert_string_to_lowercase(text):
        text = text.lower()
        return text

    def split_text_to_array(text):
        array = text.split(" ")
        return array

    def remove_empty_character(array):
        while "" in array:
            array.remove("")
        return array

    def remove_beginning_and_ending_apostrophy(array):
        # print(' Start of remove_beginning_and_ending_apostrophy')
        array = remove_beginning_apostrophy(array)
        array = remove_end_apostrophy(array)
        # print(' End of remove_beginning_and_ending_apostrophy')
        return array

    def finding_4_consecutive_unmatched_index(matching_status_of_array2):

        # print('     Start function finding_4_consecutive_unmatched_index')
        found = -1
        internal_count = 0
        general_count = 0
        matching_status_of_array2 = matching_status_of_array2
        # matching_status_of_array2=['u','m','m','m','m','u','u']
        index = 0
        for i in matching_status_of_array2:
            # print('-----------------------')
            # print('   general_count :',general_count)
            if i == "u":
                internal_count = internal_count + 1
                # print('     internal count', internal_count)
                if internal_count == 4:
                    # print('       found')
                    found = 1
                    index = general_count - internal_count + 1
                    break
            else:
                internal_count = 0
                # print('     internal count', internal_count)
            general_count = general_count + 1
        if found > 0:
            # print('     Consecutive 4 unmatched words found at index:',index)
            # print('     End of finding_4_consecutive_unmatched_index')
            return index
        else:
            # print('No consective 4 unmatched words',)
            return None

        # print('     End of finding_4_consecutive_unmatched_index')
        # print('')

    # Assigns unmatched status 'u' for all the words in both the arrays.
    # Later the status will be changed to 'm' as more and more words get matched.
    def assigning_default_u_status(length_of_array):

        # print(' Start of function assigning_default_u_status')
        q = 0
        status = []
        while q < length_of_array:
            status.append("u")
            q = q + 1
        # print('     Defaut status:')
        # print('     ',status)
        # print(' End of function assigning_default_u_status')
        return status

    def update_length_of_boundaries_for_array(array):
        new_length = len(array)
        return new_length

    def matching_4_consecutive_words():
        # print(' Start of function matching_4_consecutive_words')
        no_of_excluded_elements_at_the_end = 3
        i = 0
        j = 0
        count_of_umatched_character = 0
        while i < (length_of_array1 - no_of_excluded_elements_at_the_end):
            j = j - count_of_umatched_character
            # print(' matching_status_of_array2',matching_status_of_array2)
            j = finding_4_consecutive_unmatched_index(matching_status_of_array2)
            # print('   i:',i)
            # print('   j:',j)
            if j == None:
                break
            count_of_umatched_character = 0
            while j < (length_of_array2 - no_of_excluded_elements_at_the_end):
                # print('      j:',j)
                # print('      array2[j]: ',array2[j])
                # print('      array2[j+1]: ',array2[j+1])
                # print('      array2[j+2]: ',array2[j+2])
                # print('      array2[j+3]: ',array2[j+3])
                if (
                    array1[i] == array2[j]
                    and array1[i + 1] == array2[j + 1]
                    and array1[i + 2] == array2[j + 2]
                    and array1[i + 3] == array2[j + 3]
                ):
                    # print('         hi all 4 matched')
                    matching_status_of_array1[i] = "m"
                    matching_status_of_array1[i + 1] = "m"
                    matching_status_of_array1[i + 2] = "m"
                    matching_status_of_array1[i + 3] = "m"
                    matching_status_of_array2[j] = "m"
                    matching_status_of_array2[j + 1] = "m"
                    matching_status_of_array2[j + 2] = "m"
                    matching_status_of_array2[j + 3] = "m"
                    i = i + 3
                    j = j + 3
                    break
                else:
                    # print('     4 elements did not match')
                    count_of_umatched_character = count_of_umatched_character + 1
                    # print('     count_of_umatched_character:',count_of_umatched_character)
                j = j + 1
                # print('     Incremented j to: ',j)
            i = i + 1
            j = j + 1
            # print('     Incremented i to :',i)
            # print('     Incremented j to: ',j)
        # print('matching_status_of_array2',matching_status_of_array2)
        # print(' End of function matching_4_consecutive_words')
        # print('')

    def matching_3_consecutive_words():
        # print(' Start of matching_3_consecutive_words')
        # print(' boundaries_of_u_words_in_array1:',boundaries_of_u_words_in_array1)
        # print(' boundaries_of_u_words_in_array2:',boundaries_of_u_words_in_array2)
        length_of_boundaries_of_u_words_in_array1 = len(boundaries_of_u_words_in_array1)
        length_of_boundaries_of_u_words_in_array2 = len(boundaries_of_u_words_in_array2)
        # print(' length_of_boundaries_of_u_words_in_array1: ',length_of_boundaries_of_u_words_in_array1)
        no_of_excluded_elements_at_the_end = 2
        difference_between_unmatched_indices = 2
        k = 0
        l = 0
        while (
            k < length_of_boundaries_of_u_words_in_array1
            and l < length_of_boundaries_of_u_words_in_array2
        ):
            # Looking for 3 places for updation
            if (
                boundaries_of_u_words_in_array1[k + 1]
                - boundaries_of_u_words_in_array1[k]
            ) >= difference_between_unmatched_indices and (
                boundaries_of_u_words_in_array2[l + 1]
                - boundaries_of_u_words_in_array2[l]
            ) >= difference_between_unmatched_indices:
                # print('     ',boundaries_of_u_words_in_array1[k],',',boundaries_of_u_words_in_array1[k+1])
                i = boundaries_of_u_words_in_array1[k]
                j = boundaries_of_u_words_in_array2[l]
                # print('     k:',k)
                # print('     l:',l)
                # print('     i:',i)
                # print('     j:',j)
                found_j = False
                j_matched = 0
                count_of_umatched_character = 0
                while i <= (
                    boundaries_of_u_words_in_array1[k + 1]
                    - no_of_excluded_elements_at_the_end
                ):

                    # print('         i:',i)
                    # print('         Comparing array 1 elements:',array1[i],',',array1[i+1],',',array1[i+2])
                    # print('         array 1',array1[i])
                    j = boundaries_of_u_words_in_array2[l]
                    if found_j:
                        # print('         inside found_j if')
                        # For matching 3 words
                        j = j_matched + 3
                    # print( '        j',j)
                    while j <= (
                        boundaries_of_u_words_in_array2[l + 1]
                        - no_of_excluded_elements_at_the_end
                    ):
                        # print('             j:',j)
                        # print('         With array 2 elements:',array2[j],',',array2[j+1],',',array2[j+2])
                        if (
                            array1[i] == array2[j]
                            and array1[i + 1] == array2[j + 1]
                            and array1[i + 2] == array2[j + 2]
                        ):
                            matching_status_of_array1[i] = "m"
                            matching_status_of_array1[i + 1] = "m"
                            matching_status_of_array1[i + 2] = "m"
                            matching_status_of_array2[j] = "m"
                            matching_status_of_array2[j + 1] = "m"
                            matching_status_of_array2[j + 2] = "m"
                            # print('                 Hi. All 3 matched ')
                            i = i + 2
                            found_j = True
                            j_matched = j
                            # print('j-matched',j_matched)
                            break
                        else:
                            None
                            # print('                 3 elements did not match')
                        j = j + 1
                        # print('                 j incremented to ',j)
                    i = i + 1
            k = k + 2
            l = l + 2
        # print(' End of function matching_3_consecutive_words()')
        # print('')

    def matching_2_consecutive_words():
        # print(' Start of matching_2_consecutive_words')
        # print(' boundaries_of_u_words_in_array1:',boundaries_of_u_words_in_array1)
        # print(' boundaries_of_u_words_in_array2:',boundaries_of_u_words_in_array2)
        length_of_boundaries_of_u_words_in_array1 = len(boundaries_of_u_words_in_array1)
        length_of_boundaries_of_u_words_in_array2 = len(boundaries_of_u_words_in_array2)
        # print(' length_of_boundaries_of_u_words_in_array1: ',length_of_boundaries_of_u_words_in_array1)
        no_of_excluded_elements_at_the_end = 1
        difference_between_unmatched_indices = 1
        k = 0
        l = 0
        while (
            k < length_of_boundaries_of_u_words_in_array1
            and l < length_of_boundaries_of_u_words_in_array2
        ):
            # Looking for 2 places for updation
            if (
                boundaries_of_u_words_in_array1[k + 1]
                - boundaries_of_u_words_in_array1[k]
            ) >= difference_between_unmatched_indices and (
                boundaries_of_u_words_in_array2[l + 1]
                - boundaries_of_u_words_in_array2[l]
            ) >= difference_between_unmatched_indices:
                # print('     ',boundaries_of_u_words_in_array1[k],',',boundaries_of_u_words_in_array1[k+1])
                i = boundaries_of_u_words_in_array1[k]
                j = boundaries_of_u_words_in_array2[l]
                # print('     k',k)
                # print('     l:',l)
                # print('     i:',i)
                # print('     j:',j)
                found_j = False
                j_matched = 0
                while i <= (
                    boundaries_of_u_words_in_array1[k + 1]
                    - no_of_excluded_elements_at_the_end
                ):
                    # print('     i:',i)
                    # print('     Comparing array 1 elements:',array1[i],',',array1[i+1])
                    j = boundaries_of_u_words_in_array2[l]
                    if found_j:
                        # print('inside found_j if')
                        # For matching 2 words
                        j = j_matched + 2
                    # print( '        j',j)
                    while j <= (
                        boundaries_of_u_words_in_array2[l + 1]
                        - no_of_excluded_elements_at_the_end
                    ):
                        # print('         With array 2 elements:',array2[j],',',array2[j+1])
                        # print('             j:',j)
                        # print('         boundaries_of_u_words_in_array2[l+1]',boundaries_of_u_words_in_array2[l+1])
                        # print('             array 2',array2[j])
                        # print('             j+1:',j+1)
                        # print('             array 2',array2[j+1])
                        # The below if block compares 2 words in orig and user in a simple way
                        if array1[i] == array2[j] and array1[i + 1] == array2[j + 1]:
                            matching_status_of_array1[i] = "m"
                            matching_status_of_array1[i + 1] = "m"
                            matching_status_of_array2[j] = "m"
                            matching_status_of_array2[j + 1] = "m"
                            # print('                 Hi. All 2 matched ')
                            i = i + 1
                            found_j = True
                            j_matched = j
                            # print('j-matched',j_matched)
                            break
                        # The below if block compares 2 words in orig and user for unique case
                        #  if orig: ground swell, user :grounds well, both words should be matched.
                        # WE will first check if len(ground + swell)==len(grounds + well)
                        if len(array1[i]) + len(array1[i + 1]) == len(array2[j]) + len(
                            array2[j + 1]
                        ):
                            # print('len(ground + swell)==len(grounds + well)')
                            len(array1[i])
                            len(array2[i])
                            # print('array1[i]',array1[i])
                            # print('array2[j]',array2[j])
                            # print('len(array1[i])',len(array1[i]))
                            # print('len(array2[j])',len(array2[j]))
                            # the below if block checks if len(grounds - grounds==1 and len(swell - well)==1)
                            if (
                                abs(len(array1[i]) - len(array2[j])) == 1
                                and abs(len(array1[i + 1]) - len(array2[j + 1])) == 1
                            ):
                                # print('len(grounds - grounds==1 and len(swell - well)==1)')
                                # the below if block checks for user: grounds well, orig: ground swell
                                if len(array1[i]) > len(array2[j]):
                                    # print('len(array1[i])>len(array2[j])')
                                    # print('array1[i][-1]',array1[i][-1])
                                    # print('array2[j+1][0]',array2[j+1][0])
                                    if array1[i][-1] == array2[j + 1][0]:
                                        # print('common: ',array1[i][-1])
                                        if (
                                            array1[i][:-1] == array2[j]
                                            and array1[i + 1] == array2[j + 1][1:]
                                        ):
                                            # print('done')
                                            matching_status_of_array1[i] = "m"
                                            matching_status_of_array1[i + 1] = "m"
                                            matching_status_of_array2[j] = "m"
                                            matching_status_of_array2[j + 1] = "m"
                                            # print('                 Hi. All 2 matched ')
                                            i = i + 1
                                            found_j = True
                                            j_matched = j
                                            # print('j-matched',j_matched)
                                            break
                                    # the below if block checks for user: ground swell, orig: grounds well
                                if len(array1[i]) < len(array2[j]):
                                    # print('hurray!')
                                    # print('len(array1[i])<len(array2[j])')
                                    # print('array1[i+1][0]',array1[i+1][0])
                                    # print('array2[j][-1]',array2[j][-1])
                                    if array1[i + 1][0] == array2[j][-1]:
                                        # print('common: ',array1[i+1][0])
                                        if (
                                            array1[i + 1][1:] == array2[j + 1]
                                            and array1[i] == array2[j][:-1]
                                        ):
                                            # if(array1[i+1][1:]==array2[j+1] and array1[i]==array2[j][:-1]):
                                            # print('done')
                                            matching_status_of_array1[i] = "m"
                                            matching_status_of_array1[i + 1] = "m"
                                            matching_status_of_array2[j] = "m"
                                            matching_status_of_array2[j + 1] = "m"
                                            # print('                 Hi. All 2 matched ')
                                            i = i + 1
                                            found_j = True
                                            j_matched = j
                                            # print('j-matched',j_matched)
                                            break

                            else:
                                None
                                # print('                 2 elements did not match')
                        j = j + 1
                        # print('                 j incremented to ',j)
                    i = i + 1
            k = k + 2
            l = l + 2
        # print(' End of function matching_2_consecutive_words()')
        # print('')

    def matching_1_word():
        # print(' Start of matching_1_word()')
        # print(' boundaries_of_u_words_in_array1:',boundaries_of_u_words_in_array1)
        # print(' boundaries_of_u_words_in_array2:',boundaries_of_u_words_in_array2)
        length_of_boundaries_of_u_words_in_array1 = len(boundaries_of_u_words_in_array1)
        length_of_boundaries_of_u_words_in_array2 = len(boundaries_of_u_words_in_array2)
        # print(' length_of_boundaries_of_u_words_in_array1: ',length_of_boundaries_of_u_words_in_array1)
        no_of_excluded_elements_at_the_end = 0
        difference_between_unmatched_indices = 0
        k = 0
        l = 0
        # print('while 1 begins')
        while (
            k < length_of_boundaries_of_u_words_in_array1
            and l < length_of_boundaries_of_u_words_in_array2
        ):
            # Looking for 1 place for updation
            # print('if 1 begins')
            if (
                boundaries_of_u_words_in_array1[k + 1]
                - boundaries_of_u_words_in_array1[k]
            ) >= difference_between_unmatched_indices and (
                boundaries_of_u_words_in_array2[l + 1]
                - boundaries_of_u_words_in_array2[l]
            ) >= difference_between_unmatched_indices:
                # print('     ',boundaries_of_u_words_in_array1[k],',',boundaries_of_u_words_in_array1[k+1])
                i = boundaries_of_u_words_in_array1[k]
                j = boundaries_of_u_words_in_array2[l]
                # print('     k:',k)
                # print('     l:',l)
                # print('     i:',i)
                # print('     j:',j)
                count_of_umatched_character = 0
                # print('while 2 begins')
                while i <= (
                    boundaries_of_u_words_in_array1[k + 1]
                    - no_of_excluded_elements_at_the_end
                ):
                    # print( '        i: ',i)
                    # print('     Comparing array 1 element:',array1[i])
                    j = j - count_of_umatched_character
                    # print( '        j: ',j)
                    count_of_umatched_character = 0
                    # print('while 3 begins')
                    while j <= (
                        boundaries_of_u_words_in_array2[l + 1]
                        - no_of_excluded_elements_at_the_end
                    ):
                        # print('         With array 2 element:',array2[j])
                        # print('             j:',j)
                        # print('         boundaries_of_u_words_in_array2[l+1]',boundaries_of_u_words_in_array2[l+1])
                        # print('             array 2',array2[j])
                        # print('if 2 begins')
                        if array1[i] == array2[j]:
                            # print('                 if block 1')
                            matching_status_of_array1[i] = "m"
                            matching_status_of_array2[j] = "m"
                            # print('                 Hi. 1 word matched ')
                            # i=i+1
                            j = j + 1
                            break
                        # If original has 'a', user has 'uh' or 'oh' or 'ohh', the algorithm will mark it as matched.
                        elif array2[j] == "a" and (
                            array1[i] == "uh" or array1[i] == "oh" or array1[i] == "ohh"
                        ):
                            # print('                 elif block 1')
                            matching_status_of_array1[i] = "m"
                            matching_status_of_array2[j] = "m"
                            # print("                 Hi. 1 word matched. 'a' was forced to match with 'uh, 'oh, 'ohh")
                            # i=i+1
                            j = j + 1
                            break

                        # Added in version11 to handle continuity errors
                        # Modified on 5-Dec-2022, modified again on 24-Nov-2024
                        # If original text has 'ed' in the end,next word starts with 't',
                        #  the algorithm will mark it as matched.
                        # "chanced to" is compared to "chance to" and marked matched
                        # "spinned to" is compared to "spin to" and marked matched
                        # "endeavoured to" is compared to "endeavour to" and marked matched
                        # "belonged to" is compared to "belong to" and marked matched
                        #  "Returned tickets" is compared to "Return tickets" and marked matched
                        # "chanced to" is compared to "chance to" and marked matched
                        # "loved to" is compared to "love to" and marked matched
                        # j+1<len(array2) is added to make sure that the next word is always inside the array
                        elif (
                            j + 1 < len(array2)
                            and array2[j][-2:] == "ed"
                            and array2[j + 1][0] == "t"
                        ):
                            # print('                 elif block 2')
                            # print('                 Handling continuity errors')
                            # print('                 array2[j]',array2[j])
                            # print('                 array2[j+1]',array2[j+1])
                            # print('array1[j]: ',array1[j])
                            if array1[j] == array2[j][:-1]:
                                # print("removed d and then compared. It matched")
                                matching_status_of_array1[i] = "m"
                                matching_status_of_array2[j] = "m"
                                j = j + 1
                                break
                            elif array1[j] == array2[j][:-2]:
                                # print("removed ed and then compared. It matched")
                                matching_status_of_array1[i] = "m"
                                matching_status_of_array2[j] = "m"
                                j = j + 1
                                break
                            elif array1[j] == array2[j][:-3]:
                                # print("removed _ed and then compared. It matched")
                                matching_status_of_array1[i] = "m"
                                matching_status_of_array2[j] = "m"
                                j = j + 1
                                break
                            # added below 2 lines on 3-Apr-2025
                            count_of_umatched_character = (
                                count_of_umatched_character + 1
                            )
                            # print('                 count_of_umatched_character:',count_of_umatched_character)
                            # print('End of elif 2 block')

                        # Added in version11 to handle continuity errors
                        # Modified on 5-Dec-2022, modified again on 24-Nov-2024
                        # If user text has 'ed' in the end,next word starts with 't',
                        #  the algorithm will mark it as matched.
                        # "chanced to" is compared to "chance to" and marked matched
                        # "spinned to" is compared to "spin to" and marked matched
                        # "endeavoured to" is compared to "endeavour to" and marked matched
                        # "belonged to" is compared to "belong to" and marked matched
                        #  "Returned tickets" is compared to "Return tickets" and marked matched
                        # "chanced to" is compared to "chance to" and marked matched
                        # "loved to" is compared to "love to" and marked matched
                        # j+1<len(array2) is added to make sure that the next word is always inside the array
                        elif (
                            j + 1 < len(array1)
                            and array1[j][-2:] == "ed"
                            and array1[j + 1][0] == "t"
                        ):
                            # print('                 elif block 3')
                            # print('                 Handling continuity errors')
                            # print('                 array2[j]',array2[j])
                            # print('                 array2[j+1]',array2[j+1])
                            # print('array2[j]: ',array2[j])
                            if array1[j][:-1] == array2[j]:
                                # print("removed d and then compared. It matched")
                                matching_status_of_array1[i] = "m"
                                matching_status_of_array2[j] = "m"
                                j = j + 1
                                break
                            elif array1[j][:-2] == array2[j]:
                                # print("removed ed and then compared. It matched")
                                matching_status_of_array1[i] = "m"
                                matching_status_of_array2[j] = "m"
                                j = j + 1
                                break
                            elif array1[j][:-3] == array2[j]:
                                # print("removed _ed and then compared. It matched")
                                matching_status_of_array1[i] = "m"
                                matching_status_of_array2[j] = "m"
                                j = j + 1
                                break
                            # added below 2 lines on 3-Apr-2025
                            count_of_umatched_character = (
                                count_of_umatched_character + 1
                            )
                            # print('                 count_of_umatched_character:',count_of_umatched_character)
                            # print('End of elif 3 block')
                        # If original has 's' in the end,next word with 's' in the start,
                        #  the algorithm will mark the orignal word and user word as matched. Improved on 24-Nov-2024 by Karthik
                        # "child's song" or "childs song" is compared to "child song" and marked matched
                        # "lady's silver" or "ladys silver" is compared to "lady silver" and marked matched
                        # "the subject" is compared to "this subject" and marked matched
                        # "the spring" is compared to "this spring" and marked matched
                        # "a sad" is compared to "is sad" and marked matched
                        # Risk resolved on 24-Nov-2024: This block will check if the words are same after removing 's' at the end.
                        #  This means it will
                        #  consider mady's scissor and lady's scissor as different words now
                        # j+1<len(array2) is added to make sure that the next word is always inside the array
                        elif (
                            j + 1 < len(array2)
                            and array2[j][-1:] == "s"
                            and array2[j + 1][0] == "s"
                        ):
                            # print('                 elif block 4')
                            # print('                 Handling continuity errors')
                            # print('                 array2[j]',array2[j])
                            # print('                 array2[j+1]',array2[j+1])
                            # print('array1[j]', array1[j])
                            # print('array1[j][:-2]', array1[j][:-2])
                            # print('array2[j]', array2[j])
                            # print('array2[j][:-2]', array2[j][:-2])
                            # The below if block checks if original is'is' and user is 'a'.
                            # to handle 'is' and 'as'
                            if array1[j] == "a" and array2[j] == "is":
                                # print("original string had 'is', user had 'a'. Its matched.")
                                matching_status_of_array1[i] = "m"
                                matching_status_of_array2[j] = "m"
                                # print('                 Hi. 1 word matcheded')
                                j = j + 1
                                break
                            # The below if block removes last s character, then checks
                            if len(array1) > 0 and len(array2) > 0:
                                if array1[j] == array2[j][:-1]:
                                    # The below if block removes last s character in original, then checks
                                    # to handle childs and child, trees and tree
                                    # print('after removing last character in array2(orig), words matched')
                                    matching_status_of_array1[i] = "m"
                                    matching_status_of_array2[j] = "m"
                                    # print('                 Hi. 1 word matcheded')
                                    j = j + 1
                                    break
                                elif array1[j][:-1] == array2[j][:-2]:
                                    # The below if block removes last 2 characters in original, then checks
                                    # to handle 'this' and 'the', 'trees' and 'tree'
                                    # print('after removing last 2 characters in array2(orig), words matched')
                                    # print('word 1:',array1[j][:-1])
                                    # print('word 2:',array2[j][:-2])
                                    matching_status_of_array1[i] = "m"
                                    matching_status_of_array2[j] = "m"
                                    # print('                 Hi. 1 word matcheded')
                                    j = j + 1
                                    break
                                # elif(array1[j]=='a' and array2[j]=='is'):
                                #     #to handle 'is' and 'a'
                                #     print("original string had 'is', user had 'a'. Its matched.")
                            # added below 2 lines on 3-Apr-2025
                            count_of_umatched_character = (
                                count_of_umatched_character + 1
                            )
                            # print('                 count_of_umatched_character:',count_of_umatched_character)
                            # print("                 End of elif block 4")

                        # If user has 's' in the end,next word with 's' in the start,
                        # the algorithm will mark the orignal word and user word as matched. Improved on 24-Nov-2024 by Karthik
                        # "child song" is compared to "child's song" or "childs song" and marked matched
                        # "lady silver" is compared to "lady silver" or "ladys silver" and marked matched
                        # "is sad" or "ladys silver" is compared to "lady silver" and marked matched
                        # "the subject" is compared to "this subject" and marked matched
                        # "the spring" is compared to "this spring" and marked matched
                        # "a sad" is compared to "is sad" and marked matched
                        # Risk resolved on 24-Nov-2024: This block does not check if the words are same except 's' at the end.
                        # This means it will consider mady's scissor and lady's scissor as different words now
                        # j+1<len(array1
                        # ) is added to make sure that the next word is always inside the array
                        elif (
                            j + 1 < len(array1)
                            and array1[j][-1:] == "s"
                            and array1[j + 1][0] == "s"
                        ):
                            # print('                 elif block 5')
                            # print('                 Handling continuity errors')
                            # print('                 array1[j]',array1[j])
                            # print('                 array1[j+1]',array1[j+1])
                            # print('array1[j]', array1[j])
                            # print('length array 1', len(array1[j]))
                            # print('array1[j][-1:]', array1[j][-1:])
                            # print('array1[j][:-2]', array1[j][:-2])
                            # print('array2[j]', array2[j])
                            # print('length array 2', len(array2[j]))
                            if array1[j] == "is" and array2[j] == "a":
                                # print("original string had 'a', user had 'is'. Its matched.")
                                matching_status_of_array1[i] = "m"
                                matching_status_of_array2[j] = "m"
                                j = j + 1
                                break
                            # The below if block removes last s character, then checks
                            if len(array1) > 0 and len(array2) > 0:
                                if array1[j][:-1] == array2[j]:
                                    # The below if block removes last s character in user string, then checks
                                    # to handle childs and child, trees and tree
                                    # print('after removing last character in array1(user), words matched')
                                    matching_status_of_array1[i] = "m"
                                    matching_status_of_array2[j] = "m"
                                    j = j + 1
                                    break
                                elif array1[j][:-2] == array2[j][:-1]:
                                    # The below if block removes last 2 characters in original, then checks
                                    # to handle 'this' and 'the', 'trees' and 'tree'
                                    # print('after removing last 2 characters in array1(user), words matched')
                                    # print('word 1:',array1[j][:-2])
                                    # print('word 2:',array2[j][:-1])
                                    matching_status_of_array1[i] = "m"
                                    matching_status_of_array2[j] = "m"
                                    j = j + 1
                                    break
                            # added below 2 lines on 3-Apr-2025
                            count_of_umatched_character = (
                                count_of_umatched_character + 1
                            )
                            # print('                 count_of_umatched_character:',count_of_umatched_character)
                            # print("                 End of elif block 5")
                        # If original has 's' in the end,next word with 'ce' or 'ci' or 'cy' in the start,
                        # the algorithm will mark it as matched.
                        # "this century" is compared to "the century" and marked matched
                        # "this city" is compared to "the city" and marked matched
                        # "this cyborg" is compared to "the cyborg" and marked matched
                        # When ‘c‘ comes directly before the letters ‘e‘, ‘i‘ or ‘y‘ we use the /s/ sound.
                        # in other cases we use a /k/ sound.
                        # Risk: This block does not check if the words are same except 's' at the end. This means it will
                        # still consider mady's scissor and lady's scissor as same words
                        # j+1<len(array2) is added to make sure that the next word is always inside the array
                        elif (
                            j + 1 < len(array2)
                            and array2[j][-1:] == "s"
                            and (
                                array2[j + 1][:2] == "ce"
                                or array2[j + 1][:2] == "ci"
                                or array2[j + 1][:2] == "cy"
                            )
                        ):
                            # print('                 elif block 6')
                            # print('                 Handling continuity errors')
                            # print('                 array2[j]',array2[j])
                            # print('                 array2[j+1]',array2[j+1])
                            matching_status_of_array1[i] = "m"
                            matching_status_of_array2[j] = "m"
                            # print('                 Hi. 1 word matched with next word starting with ce, ci, cy')
                            j = j + 1
                            break
                        # If user has 's' in the end,next word with 'ce' or 'ci' or 'cy' in the start, the algorithm will
                        #  mark it as matched.
                        # "this century" is compared to "the century" and marked matched
                        # "this city" is compared to "the city" and marked matched
                        # "this cyborg" is compared to "the cyborg" and marked matched
                        # When ‘c‘ comes directly before the letters ‘e‘, ‘i‘ or ‘y‘ we use the /s/ sound.
                        # in other cases we use a /k/ sound.
                        # Risk: This block does not check if the words are same except 's' at the end. This means it will
                        # still consider mady's scissor and lady's scissor as same words
                        # j+1<len(array1) is added to make sure that the next word is always inside the array
                        elif (
                            j + 1 < len(array1)
                            and array1[j][-1:] == "s"
                            and (
                                array1[j + 1][:2] == "ce"
                                or array1[j + 1][:2] == "ci"
                                or array1[j + 1][:2] == "cy"
                            )
                        ):
                            # print('                 elif block 7')
                            # print('                 Handling continuity errors')
                            # print('                 array1[j]',array1[j])
                            # print('                 array1[j+1]',array1[j+1])
                            matching_status_of_array1[i] = "m"
                            matching_status_of_array2[j] = "m"
                            # print('                 Hi. 1 word matched with next word starting with ce, ci, cy')
                            j = j + 1
                            break
                        # If user word is 'a', original word is 'the', having previous word with 'th' or 'd'
                        #  in the ending, the algorithm will mark it as matched.
                        # "with a motion" is compared to "with the motion" , having previous words ending
                        # with 'th' ot 'd' are marked matched
                        # j+1<len(array1) is added to make sure that the next word is always inside the array
                        elif (
                            j + 1 < len(array1)
                            and array1[j] == "a"
                            and array2[j] == "the"
                            and (
                                array1[j - 1][-2:] == "th" or array1[j - 1][-1:] == "d"
                            )
                        ):
                            # if(array1[j]=='a' and array2[j]=='the' and (array1[j-1][-2:]=='th' or array1[j-1][-1:]=='d')):
                            # print('                 elif block 8')
                            # print('                 Handling continuity errors')
                            # print('                 array1[j]',array1[j])
                            # print('                 array2[j]',array2[j])
                            # print('                 array1[j-1]',array1[j-1])
                            matching_status_of_array1[i] = "m"
                            matching_status_of_array2[j] = "m"
                            # print("                 Hi. 'a' was matched with 'the' + having previous word ending with 'th' or 'd'")
                            j = j + 1
                            break
                        # If original word is 'a', user word is 'the', having previous word with 'th' or 'd'  in the ending,
                        #  the algorithm will mark it as matched.
                        # "with a motion" is compared to "with the motion" , having previous words ending with 'th' ot 'd'
                        # are marked matched
                        # j+1<len(array1) is added to make sure that the next word is always inside the array
                        elif (
                            j + 1 < len(array1)
                            and array1[j] == "the"
                            and array2[j] == "a"
                            and (
                                array1[j - 1][-2:] == "th" or array1[j - 1][-1:] == "d"
                            )
                        ):
                            # print('                 elif block 9')
                            # print('                 Handling continuity errors')
                            # print('                 array1[j]',array1[j])
                            # print('                 array2[j]',array2[j])
                            # print('                 array1[j-1]',array1[j-1])
                            matching_status_of_array1[i] = "m"
                            matching_status_of_array2[j] = "m"
                            # print("                 Hi. 'a' was matched with 'the' + having previous word ending with 'th' or 'd'")
                            j = j + 1
                            break
                        # If last character of a word in original = first character of next word in original (orig: team merchant, user: tea merchant)
                        #  the algorithm will mark the orignal word and user word as matched. Improved on 22-Dec-2024 by Karthik
                        # "team merchant" is compared to "tea merchant" and marked matched
                        # "cant turn" is compared to "can turn" and marked matched
                        # j+1<len(array2) is added to make sure that the next word is always inside the array
                        elif j + 1 < len(array2) and array2[j][-1] == array2[j + 1][0]:
                            # print('                 elif block 10')
                            # print('                 Handling continuity errors')
                            # print('                 array2[j]',array2[j])
                            # print('                 array2[j+1]',array2[j+1])
                            # print('                 array1[j]', array1[j])
                            # print('array1[j][:-2]', array1[j][:-2])
                            # print('                 array2[j]', array2[j])
                            # print('array2[j][:-2]', array2[j][:-2])
                            # print('                 len(array1): ', len(array1))
                            # print('                 len(array2): ', len(array2))

                            # The below if block removes last character of original, then checks between orig and user word
                            if len(array1) > 0 and len(array2) > 0:
                                # print('                     array1[j]', array1[j])
                                # print('                     array2[j][:-1]', array2[j][:-1])
                                if array1[j] == array2[j][:-1]:
                                    # print('                         after removing last character in array2(orig), words matched')
                                    matching_status_of_array1[i] = "m"
                                    matching_status_of_array2[j] = "m"
                                    # print('                         Hi. 1 word matchded')
                                    j = j + 1
                                    break
                            # added below 2 lines on 3-Apr-2025
                            count_of_umatched_character = (
                                count_of_umatched_character + 1
                            )
                            # print('                 count_of_umatched_character:',count_of_umatched_character)
                            # print("                 End of elif block 10")
                        # If last character of a word in user = first character of next word in user (orig: tea merchant, user: team merchant)
                        #  the algorithm will mark the orignal word and user word as matched. Improved on 22-Dec-2024 by Karthik
                        # "team merchant" is compared to "tea merchant" and marked matched
                        # "cant turn" is compared to "can turn" and marked matched
                        # j+1<len(array1) is added to make sure that the next word is always inside the array
                        elif j + 1 < len(array1) and array1[j][-1] == array1[j + 1][0]:
                            # print('                 elif block 11')
                            # print('                 Handling continuity errors')
                            # print('                 array2[j]',array2[j])
                            # print('                 array2[j+1]',array2[j+1])
                            # print('array1[j]', array1[j])
                            # print('array1[j][:-2]', array1[j][:-2])
                            # print('array2[j]', array2[j])
                            # print('array2[j][:-2]', array2[j][:-2])
                            # print('len(array1): ', len(array1))
                            # print('len(array2): ', len(array2))

                            # The below if block removes last character of original, then checks between orig and user word
                            if len(array1) > 0 and len(array2) > 0:
                                # print('array1[j][:-1]', array1[j][:-1])
                                # print('array2[j]', array2[j])
                                if array1[j][:-1] == array2[j]:
                                    # print('after removing last character in array1(user), words matched')
                                    matching_status_of_array1[i] = "m"
                                    matching_status_of_array2[j] = "m"
                                    # print('                 Hi. 1 word matchded')
                                    j = j + 1
                                    break
                            # added below 2 lines on 3-Apr-2025
                            count_of_umatched_character = (
                                count_of_umatched_character + 1
                            )
                            # print('                 count_of_umatched_character:',count_of_umatched_character)
                            # print("                 End of elif block 11")
                        # If first character of a word in original = last character of previous word in original (orig: just tall, user: just all)
                        #  the algorithm will mark the orignal word and user word as matched. Improved on 25-Dec-2024 by Karthik
                        # "just tall" is compared to "just all" and marked matched
                        # j+1<len(array2) is changed to j<len(array2) to consider the last word of original.
                        # This block will not work if there is mistake in the 1st word.

                        elif j < len(array2) and array2[j][0] == array2[j - 1][-1]:
                            # print('                 elif block 12')
                            # print('                 Handling continuity errors')
                            # print('                 array2[j][0]',array2[j][0])
                            # print('                 array2[j-1][-1]',array2[j-1][-1])
                            # print('array1[j]', array1[j])
                            # print('array1[j][:-2]', array1[j][:-2])
                            # print('array2[j]', array2[j])
                            # print('array2[j][:-2]', array2[j][:-2])
                            # print('len(array1): ', len(array1))
                            # print('len(array2): ', len(array2))

                            # The below if block removes the first character of original, then checks between orig and user word
                            if len(array1) > 0 and len(array2) > 0:
                                # print('testing')
                                # print('array1[j]', array1[j])
                                # print('array2[j][1:]', array2[j][1:])
                                if array1[j] == array2[j][1:]:
                                    # print('after removing first character in array2(orig), words matched in orig and user')
                                    matching_status_of_array1[i] = "m"
                                    matching_status_of_array2[j] = "m"
                                    # print('                 Hi. 1 word matchded')
                                    j = j + 1
                                    break
                            # added below 2 lines on 3-Apr-2025
                            count_of_umatched_character = (
                                count_of_umatched_character + 1
                            )
                            # print('                 count_of_umatched_character:',count_of_umatched_character)
                            # print("                 End of elif block 12")
                        # If first character of a word in user = last character of previous word in user (orig: just all, user: just tall)
                        #  the algorithm will mark the orignal word and user word as matched. Improved on 25-Dec-2024 by Karthik
                        # "just tall" is compared to "just all" and marked matched
                        # j+1<len(array2) is changed to j<len(array2) to consider the last word of original.
                        # This block will not work if there is mistake in the 1st word.

                        elif j < len(array1) and array1[j][0] == array1[j - 1][-1]:
                            # print('                 elif block 13')
                            # print('                 Handling continuity errors')
                            # print('                 array2[j]',array2[j])
                            # print('                 array2[j+1]',array2[j+1])
                            # print('                 array1[j]', array1[j])
                            # print('                 array2[j]', array2[j])
                            # print('                 len(array1): ', len(array1))
                            # print('                 len(array2): ', len(array2))

                            # The below if block removes first character of user, then checks between orig and user word
                            if len(array1) > 0 and len(array2) > 0:
                                # print('testing')
                                # print('array1[j][1:]', array1[j][1:])
                                # print('array2[j]', array2[j])
                                if array1[j][1:] == array2[j]:
                                    # print('after removing first character of mistake word in array1(user), words matched')
                                    matching_status_of_array1[i] = "m"
                                    matching_status_of_array2[j] = "m"
                                    # print('                 Hi. 1 word matchded')
                                    j = j + 1
                                    break
                            # added below 2 lines on 3-Apr-2025
                            count_of_umatched_character = (
                                count_of_umatched_character + 1
                            )
                            # print('                 count_of_umatched_character:',count_of_umatched_character)
                            # print("                 End of elif block 13")
                        else:
                            # print('                 1 word did not match')
                            count_of_umatched_character = (
                                count_of_umatched_character + 1
                            )
                            # print('                 count_of_umatched_character:',count_of_umatched_character)
                        j = j + 1
                        # print('         j incremented to ',j)
                    i = i + 1
                    # print('     i incremented to ',i)
            # else:
            #     l=l-2

            k = k + 2
            l = l + 2
        # print(' End  of matching_1_word()')
        # print('')

    def setting_boundaries(array):
        # print(' Start of setting_boundaries')
        array = array
        length_of_array = len(array)
        boundary = []
        if array[0] == "u":
            var1 = "u"
            var2 = "m"
            boundary.append(0)
        else:
            var1 = "m"
            var2 = "u"
        for i in range(length_of_array - 1):
            if array[i] == var1 and array[i + 1] == var2:
                # print('found',var1,'at:',i)
                # print('found',var2,'at:',i+1)
                if var1 == "u":
                    boundary.append(i)
                else:
                    boundary.append(i + 1)
                temp = var1
                var1 = var2
                var2 = temp
        if array[length_of_array - 1] == "u":
            boundary.append(length_of_array - 1)
            # print(i)
            # print('Boundary: ', boundary)
        # print(' End of setting_boundaries')
        # print()
        return boundary

    def print_user_friendly_output():
        array_for_full_text = []
        # print('len(array2): ',len(array2))
        for e in range(len(array2)):
            if matching_status_of_array2[e] == "m":
                array_for_full_text.append(list_for_picking_full_text[e])
                array_for_full_text.append(" ")
            else:
                array_for_full_text.append("(")
                array_for_full_text.append(list_for_picking_full_text[e])
                array_for_full_text.append(")")
                array_for_full_text.append(" ")

        # print('')
        array_for_full_text = "".join(array_for_full_text)
        # print('User friendly output:',array_for_full_text)

        array_for_mistake_words = []
        for e in range(len(array2)):
            if matching_status_of_array2[e] == "u":
                array_for_mistake_words.append(list_for_picking_mistake_words[e])
                array_for_mistake_words.append(" ")
        array_for_mistake_words = "".join(array_for_mistake_words)

        # for e in range(len(array2)):
        #     if(matching_status_of_array2[e]=='u'):
        #         print('Index of mistake words :',e)
        # print('Mistake words:',array_for_mistake_words)

    def remove_kink():
        # print(' Start of remove_kink')
        length_of_boundaries_of_u_words_in_array1 = len(boundaries_of_u_words_in_array1)
        length_of_boundaries_of_u_words_in_array2 = len(boundaries_of_u_words_in_array2)
        # print('length_of_boundaries_of_u_words_in_array1',length_of_boundaries_of_u_words_in_array1)
        # print('length_of_boundaries_of_u_words_in_array2',length_of_boundaries_of_u_words_in_array2)
        no_of_kink_elements = abs(
            length_of_boundaries_of_u_words_in_array2
            - length_of_boundaries_of_u_words_in_array1
        )
        # print('no_of_kink_elements',no_of_kink_elements)
        if (
            length_of_boundaries_of_u_words_in_array1
            > length_of_boundaries_of_u_words_in_array2
        ):
            # print('boundaries_of_u_words_in_array1 is more than boundaries_of_u_words_in_array2')
            k = 0
            while (
                length_of_boundaries_of_u_words_in_array1
                != length_of_boundaries_of_u_words_in_array2
            ):
                # Making sure k is atleast zero
                if k < 0:
                    k = 0
                while k < length_of_boundaries_of_u_words_in_array1 - 1:
                    # print('k: ',k)
                    # print('length_of_boundaries_of_u_words_in_array1',length_of_boundaries_of_u_words_in_array1)
                    # print('no_of_kink_elements',no_of_kink_elements)
                    if (
                        k
                        >= (
                            length_of_boundaries_of_u_words_in_array1
                            - no_of_kink_elements
                        )
                        and no_of_kink_elements > 0
                    ):
                        # print('yes')
                        count = 0
                        while count < no_of_kink_elements:
                            # print('inside while')
                            boundaries_of_u_words_in_array1.pop(k)
                            count = count + 1
                            length_of_boundaries_of_u_words_in_array1 = (
                                update_length_of_boundaries_for_array(
                                    boundaries_of_u_words_in_array1
                                )
                            )
                            # print('boundaries',boundaries_of_u_words_in_array1)
                            # print('length_of_boundaries_of_u_words_in_array1',length_of_boundaries_of_u_words_in_array1)
                        break
                    if (
                        array1[boundaries_of_u_words_in_array1[k] - 1]
                        == array2[boundaries_of_u_words_in_array2[k] - 1]
                    ) and (
                        array1[boundaries_of_u_words_in_array1[k + 1] + 1]
                        == array2[boundaries_of_u_words_in_array2[k + 1] + 1]
                    ):
                        # print('matched')
                        None
                    else:
                        # print('not matched')
                        # print('             array 1:left:',boundaries_of_u_words_in_array1[k])
                        # print('             array 2:left:',boundaries_of_u_words_in_array2[k])
                        # print('             array 1:right:',boundaries_of_u_words_in_array1[k+1])
                        # print('             array 2:right:',boundaries_of_u_words_in_array2[k+1])
                        # print('boundaries_of_u_words_in_array1:',boundaries_of_u_words_in_array1)
                        boundaries_of_u_words_in_array1.pop(k)
                        # print('boundaries_of_u_words_in_array1:',boundaries_of_u_words_in_array2)
                        boundaries_of_u_words_in_array1.pop(k)
                        no_of_kink_elements = no_of_kink_elements - 2
                        length_of_boundaries_of_u_words_in_array1 = len(
                            boundaries_of_u_words_in_array1
                        )
                        # print('boundaries_of_u_words_in_array1:',boundaries_of_u_words_in_array1)
                        # print('length ', len(boundaries_of_u_words_in_array1))
                        k = k - 2
                        break
                    k = k + 2
                    # print('k',k)
                    # print('no_of_kink_elements',no_of_kink_elements)
            # print('     Successfully removed_kinks!')
        elif (
            length_of_boundaries_of_u_words_in_array2
            > length_of_boundaries_of_u_words_in_array1
        ):
            # print('boundaries_of_u_words_in_array2 is more than boundaries_of_u_words_in_array1')
            k = 0
            # -------------------------------------------------------------------------
            while (
                length_of_boundaries_of_u_words_in_array1
                != length_of_boundaries_of_u_words_in_array2
            ):
                # Making sure k is atleast zero
                if k < 0:
                    k = 0
                while k < length_of_boundaries_of_u_words_in_array2 - 1:
                    # print('k: ',k)
                    # print('length_of_boundaries_of_u_words_in_array2',length_of_boundaries_of_u_words_in_array2)
                    # print('no_of_kink_elements',no_of_kink_elements)
                    if (
                        k
                        >= (
                            length_of_boundaries_of_u_words_in_array2
                            - no_of_kink_elements
                        )
                        and no_of_kink_elements > 0
                    ):
                        # print('yes')
                        count = 0
                        while count < no_of_kink_elements:
                            # print('inside while')
                            boundaries_of_u_words_in_array2.pop(k)
                            count = count + 1
                            length_of_boundaries_of_u_words_in_array2 = (
                                update_length_of_boundaries_for_array(
                                    boundaries_of_u_words_in_array2
                                )
                            )
                            # print('boundaries',boundaries_of_u_words_in_array2)
                            # print('length_of_boundaries_of_u_words_in_array2',length_of_boundaries_of_u_words_in_array2)
                        break
                    if (
                        array1[boundaries_of_u_words_in_array1[k] - 1]
                        == array2[boundaries_of_u_words_in_array2[k] - 1]
                    ) and (
                        array1[boundaries_of_u_words_in_array1[k + 1] + 1]
                        == array2[boundaries_of_u_words_in_array2[k + 1] + 1]
                    ):
                        # print('matched')
                        None
                    else:
                        # print('not matched')
                        # print('             array 1:left:',boundaries_of_u_words_in_array1[k])
                        # print('             array 2:left:',boundaries_of_u_words_in_array2[k])
                        # print('             array 1:right:',boundaries_of_u_words_in_array1[k+1])
                        # print('             array 2:right:',boundaries_of_u_words_in_array2[k+1])
                        # print('boundaries_of_u_words_in_array2:',boundaries_of_u_words_in_array2)
                        boundaries_of_u_words_in_array2.pop(k)
                        # print('boundaries_of_u_words_in_array2:',boundaries_of_u_words_in_array2)
                        boundaries_of_u_words_in_array2.pop(k)
                        no_of_kink_elements = no_of_kink_elements - 2
                        length_of_boundaries_of_u_words_in_array2 = len(
                            boundaries_of_u_words_in_array2
                        )
                        # print('boundaries_of_u_words_in_array2:',boundaries_of_u_words_in_array2)
                        # print('length ', len(boundaries_of_u_words_in_array2))
                        k = k - 2
                        break
                    k = k + 2
                    # print('k',k)
                    # print('no_of_kink_elements',no_of_kink_elements)
            # print('     Successfully removed_kinks!')
        else:
            # print('length_of_boundaries_of_u_words_in_array2 is equal to length_of_boundaries_of_u_words_in_array1')
            # print('     Kinks not present!')
            None
        # print(' End of remove_kink')

    start = time.time()
    # print('start time: ',start)

    # user_string="And the little Swallow began to think,"
    # orig_string="And the little Swallow began to think, "

    # user_string="“No I won’t,” said Ammu. “Priya is a cry-baby”."
    # orig_string="“No I won’t,” said Ammu. “Priya is a cry-baby”."

    # user_string="there is ground swell there is ground swell there is ground swell there is ground swell a b"
    # orig_string="there is ground swell there is ground swell there is ground swell there is ground swell a b"

    # user_string="Zara said, “I will play  trick tody!” she turned tatoy mouse into a real one. Everyone screamed in surprise!"
    # orig_string="Zara said, “I will play a trick today!” She turned ta toy mouse into a real one. Everyone screamed in surprise!"

    # user_string="a b short t"
    # orig_string="a b short t"

    # user_string="1 2 3 4 5 6 7 8 9 10 11 12 13 14 15 16 17 18"
    # orig_string="1 2 3 4 5 6 7 8 9 10 11 12 13 14 15 16 17 18"

    # user_string="a b c d e f g h i j k l m n o p q r"
    # orig_string="a b c d e f g h i j k l m n o p q r"

    # user_string="he had been a kissed turn"
    # orig_string="He had been a kiss’d turn"

    # user_string="just tall men are good"
    # orig_string="just all men are good"

    # user_string="gist all men are good"
    # orig_string="just tall men are good"

    # user_string="just timid men are good"
    # orig_string="just imid men are good"

    # user_string="just tall lucks are good"
    # orig_string="just tallh hucks are good"

    # user_string="He had been a them merchant"
    # orig_string="He had been a tea merchant"

    # print('text1 raw : ',user_string)
    # print('text2 raw : ',orig_string)
    # print('')

    text1 = convert_short_forms_to_full_forms(user_string)
    text2 = convert_short_forms_to_full_forms(orig_string)

    # print('After running convert_short_forms_to_full_forms: ')
    # print('text1: ',text1)
    # print('text2: ',text2)
    # print('')

    text1 = convert_string_to_lowercase(text1)
    text2 = convert_string_to_lowercase(text2)
    # print('After running convert_string_to_lowercase: ')
    # print('text1: ',text1)
    # print('text2: ',text2)
    # print('')

    # the below funtion was between remove_main_punctuation() and handle_homophones(text1)
    text1 = standardize_single_quotation_mark(text1)
    text2 = standardize_single_quotation_mark(text2)
    # print('After running standardize_single_quotation_mark')
    # print('text1: ',text1)
    # print('text2: ',text2)
    # print('')

    list = split_or_join_words(text1, text2)
    text1 = list[0]
    text2 = list[1]
    # print('list',list)
    # print('After running split_or_join_words')
    # print('text1: ',text1)
    # print('text2: ',text2)
    # print('')

    text1 = remove_main_punctuation(text1)
    text2 = remove_main_punctuation(text2)
    # print('After running remove_main_punctuation')
    # print('text1: ',text1)
    # print('text2: ',text2)
    # print('')

    # the below functions were moved up on 24-Dec-2024
    # text1=standardize_single_quotation_mark(text1)
    # text2=standardize_single_quotation_mark(text2)
    # print('After running standardize_single_quotation_mark')
    # print('text1: ',text1)
    # print('text2: ',text2)
    # print('')

    # print('Before handle_homophones')
    # print('text1: ',text1)
    # print('text2: ',text2)
    text1 = handle_homophones(text1)
    text2 = handle_homophones(text2)
    # print('After running handle_homophones')
    # print('text1: ',text1)
    # print('text2: ',text2)
    # print('')

    text1 = replacing_apostrophe_s_to_just_s(text1)
    text2 = replacing_apostrophe_s_to_just_s(text2)
    # print('text1: ',text1)
    # print('text2: ',text2)

    text1 = standardize_british_american_english(text1)
    text2 = standardize_british_american_english(text2)
    # print('text1: ',text1)
    # print('text2: ',text2)

    array1 = split_text_to_array(text1)
    array2 = split_text_to_array(text2)
    # print('array1: ',array1)
    # print('array2: ',array2)

    # start=time.time()
    # print('start time: ',start)
    array1 = convert_number_to_numeral(array1)
    array2 = convert_number_to_numeral(array2)
    # print('array1 after convert_number_to_numeral: ',array1)
    # print('array2 after convert_number_to_numeral: ',array2)

    # Split each string in array1 by spaces and flatten the result
    # Added on 26-Nov-204
    # Here ['sixty eight'] is converted to ['sixty', 'eight'] in array1
    # Previously convert_number_to_numeral changed '68' to 'sixty eight' in user string.
    # Original string has 'sixty', 'eight'
    array1 = [word for item in array1 for word in item.split()]
    # Below line is commentted because conversion for arrray2 is not required because
    # original string always use numeral (eg: sixty eight, not 68)
    # array2 = [word for item in array2 for word in item.split()]
    # print('array1: ',array1)
    # print('array2: ',array2)

    array1 = remove_empty_character(array1)
    array2 = remove_empty_character(array2)
    # print('array1: ',array1)
    # print('array2: ',array2)

    array1 = remove_beginning_and_ending_apostrophy(array1)
    array2 = remove_beginning_and_ending_apostrophy(array2)
    # print('array1: ',array1)
    # print('array2: ',array2)

    # array1=['1','2','3','4','5','6','7','8','9','10']
    # array2=['1','2','3','4','5','6']
    length_of_array1 = len(array1)
    length_of_array2 = len(array2)

    # Assigning default u status to both array2
    matching_status_of_array1 = assigning_default_u_status(length_of_array1)
    matching_status_of_array2 = assigning_default_u_status(length_of_array2)

    length_of_array1 = len(array1)
    length_of_array2 = len(array2)
    # print('Length of array 1: ',length_of_array1)
    # print('Length of array 2: ',length_of_array2)
    # print('')

    # boundaries_of_u_words_in_array1=[]
    # boundaries_of_u_words_in_array2=[]

    # print('matching_status_of_array1: ',matching_status_of_array1)
    # print('matching_status_of_array2: ',matching_status_of_array2)

    # Matching 4 consecutive words
    matching_4_consecutive_words()

    # Creating boundaries after 4 word matching and removing kinks in it
    boundaries_of_u_words_in_array1 = setting_boundaries(matching_status_of_array1)
    boundaries_of_u_words_in_array2 = setting_boundaries(matching_status_of_array2)
    remove_kink()

    # print('matching_status_of_array1: ',matching_status_of_array1)
    # print('matching_status_of_array2: ',matching_status_of_array2)

    # Initializing
    length_of_boundaries_of_u_words_in_array1 = 0
    length_of_boundaries_of_u_words_in_array2 = 0

    # Matching 3 consecutive words
    matching_3_consecutive_words()

    # Creating boundaries after 3 word matching and removing kinks in it
    boundaries_of_u_words_in_array1 = setting_boundaries(matching_status_of_array1)
    boundaries_of_u_words_in_array2 = setting_boundaries(matching_status_of_array2)
    remove_kink()

    # print('matching_status_of_array1: ',matching_status_of_array1)
    # print('matching_status_of_array2: ',matching_status_of_array2)

    # Matching 2 consecutive words
    matching_2_consecutive_words()

    # Creating boundaries after 2 word matching and removing kinks in it
    boundaries_of_u_words_in_array1 = setting_boundaries(matching_status_of_array1)
    boundaries_of_u_words_in_array2 = setting_boundaries(matching_status_of_array2)
    remove_kink()

    # print('matching_status_of_array1: ',matching_status_of_array1)
    # print('matching_status_of_array2: ',matching_status_of_array2)

    matching_1_word()

    # print('matching_status_of_array1: ',matching_status_of_array1)
    # print('matching_status_of_array2: ',matching_status_of_array2)

    list_for_picking_mistake_words = create_list_for_picking_mistake_words(orig_string)
    list_for_picking_full_text = create_list_for_picking_full_text(orig_string)
    # print('list_for_picking_mistake_words',list_for_picking_mistake_words)
    # print('list_for_picking_full_text',list_for_picking_full_text)

    # print('array1:',array1)
    # print('array2:',array2)
    # print('')
    # print('User text:',user_string)
    print_user_friendly_output()
    # print('')

    # end=time.time()
    # print('start time: ',start)
    # print('end time: ',end)
    # print('duraion:',end-start)

    unmatchedIndexes = []
    for i in range(len(matching_status_of_array2)):
        if matching_status_of_array2[i] == "u":
            unmatchedIndexes.append(i)
    return unmatchedIndexes
