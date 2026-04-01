# Blitzo Live Client v2

import cv2
import datetime
import logging

logging.basicConfig(level=logging.DEBUG, format='%(asctime)s - %(levelname)s - %(message)s')

class BlitzoLiveClient:
    def __init__(self):
        self.video_capture = None
        self.is_running = False

    def start_capture(self):
        logging.debug('Starting video capture.')
        try:
            self.video_capture = cv2.VideoCapture(0)
            if not self.video_capture.isOpened():
                raise Exception('Could not open video device.')
            self.is_running = True
            logging.info('Video capture started.')
        except Exception as e:
            logging.error(f'Error starting video capture: {e}')
            self.is_running = False

    def capture_image(self):
        if not self.is_running:
            logging.warning('Video capture is not running.')
            return None
        ret, frame = self.video_capture.read()
        if not ret:
            logging.error('Failed to capture image.')
            return None
        logging.info('Image captured successfully.')
        return frame

    def save_image(self, frame):
        filename = f'capture_{datetime.datetime.now().strftime('%Y%m%d_%H%M%S')}.png'
        try:
            cv2.imwrite(filename, frame)
            logging.info(f'Image saved as {filename}.')
        except Exception as e:
            logging.error(f'Error saving image: {e}')

    def stop_capture(self):
        if self.video_capture:
            self.video_capture.release()
            self.is_running = False
            logging.info('Video capture stopped.')

if __name__ == '__main__':
    client = BlitzoLiveClient()
    client.start_capture()
    frame = client.capture_image()
    if frame is not None:
        client.save_image(frame)
    client.stop_capture()
