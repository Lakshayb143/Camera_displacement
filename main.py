import cv2
import sys
from loguru import logger
from threading import Thread
import queue
import time
import numpy as np

logger.add("app.log", rotation="500 MB", retention="10 days", enqueue=True)  # File
logger.add(sys.stdout, level="INFO")   # Terminal

class VideoCaptureProducer(Thread):
    def __init__(self, src, frame_queue, max_queue=20):
        super().__init__()
        self.cap = cv2.VideoCapture(src)
        if not self.cap.isOpened():
            logger.error(f"Cannot open video source: {src}")
            raise IOError(f"Cannot open video source: {src}")
        self.frame_queue = frame_queue
        self.stop_signal = False
        self.max_queue = max_queue

    def run(self):
        logger.info("Producer thread started")
        while not self.stop_signal:
            ret, frame = self.cap.read()
            if not ret:
                logger.warning("No frame received from camera.")
                self.stop_signal = True
                break
            try:
                self.frame_queue.put(frame, timeout=1)  # blocks if full
            except queue.Full:
                logger.warning("Frame queue full, waiting...")
        self.cap.release()
        logger.info("Producer thread stopped (camera released)")

    def stop(self):
        self.stop_signal = True

class FrameProcessorConsumer(Thread):
    def __init__(self, frame_queue, output_path="output.avi", fps=20.0):
        super().__init__()
        self.frame_queue = frame_queue
        self.stop_signal = False
        self.output_path = output_path
        self.video_writer = None
        self.fps = fps

        # ORB feature detector and matcher
        self.orb = cv2.ORB_create(1000)
        self.bf_matcher = cv2.BFMatcher(cv2.NORM_HAMMING, crossCheck=True)

        # Storage for reference frame features
        self.ref_gray = None
        self.ref_keypoints = None
        self.ref_descriptors = None

        # Define initial fixed ROIs - could be adjusted for your application
        # Format: list of (x, y, w, h) in reference frame coordinates
        self.rois = [
            np.array([[526, 459], [529, 327], [649, 353], [730, 457]], dtype=np.float32),  # triangle ROI
        ]

    def initialize_reference(self, frame):
        self.ref_gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
        self.ref_keypoints, self.ref_descriptors = self.orb.detectAndCompute(self.ref_gray, None)
        logger.info(f"Reference frame initialized with {len(self.ref_keypoints)} features")

    def warp_rois(self, H):
        """Warp polygon ROIs using homography matrix H"""
        warped_rois = []
        for roi_points in self.rois:
            # roi_points shape: Nx2
            points = roi_points.reshape(-1, 1, 2)  # shape Nx1x2 for perspectiveTransform
            warped_points = cv2.perspectiveTransform(points, H)
            warped_rois.append(warped_points.reshape(-1, 2))
        return warped_rois

    def run(self):
        logger.info("Consumer thread started")
        while not self.stop_signal:
            try:
                frame = self.frame_queue.get(timeout=1)
            except queue.Empty:
                continue

            # Initialize reference on first frame
            if self.ref_gray is None:
                self.initialize_reference(frame)
                # Also setup VideoWriter after reference frame is ready
                h, w = frame.shape[:2]
                fourcc = cv2.VideoWriter_fourcc(*"XVID")
                self.video_writer = cv2.VideoWriter(
                    self.output_path, fourcc, self.fps, (w, h)
                )
                logger.info(f"VideoWriter initialized, saving to {self.output_path}")

                # Draw initial ROIs on frame
                for points in self.rois:
                    pts = points.astype(int)
                    cv2.polylines(frame, [pts], isClosed=True, color=(0, 255, 0), thickness=2)
                cv2.imshow("Current Frame", frame)
                self.video_writer.write(frame)
                self.frame_queue.task_done()
                continue

            # Convert to grayscale for matching
            gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
            kp, des = self.orb.detectAndCompute(gray, None)
            if des is None or self.ref_descriptors is None:
                logger.warning("No descriptors found in frame, skipping.")
                self.frame_queue.task_done()
                continue

            # Match features
            matches = self.bf_matcher.match(self.ref_descriptors, des)
            matches = sorted(matches, key=lambda x: x.distance)
            good_matches = matches[:50]  # top 50 matches

            if len(good_matches) < 10:
                logger.warning(f"Too few good matches ({len(good_matches)}), skipping frame.")
                self.frame_queue.task_done()
                continue

            # Extract matched keypoints positions
            src_pts = np.float32([self.ref_keypoints[m.queryIdx].pt for m in good_matches]).reshape(-1, 1, 2)
            dst_pts = np.float32([kp[m.trainIdx].pt for m in good_matches]).reshape(-1, 1, 2)

            # Compute homography with RANSAC to handle outliers
            H, mask = cv2.findHomography(src_pts, dst_pts, cv2.RANSAC, 5.0)
            if H is None:
                logger.warning("Homography could not be computed.")
                self.frame_queue.task_done()
                continue
            
            warped_rois = self.warp_rois(H)

            # Calculate mean displacement: average Euclidean distance between original and warped ROI centroids
            displacements = []
            for orig_roi, warped_roi in zip(self.rois, warped_rois):
                orig_centroid = np.mean(orig_roi, axis=0)
                warped_centroid = np.mean(warped_roi, axis=0)
                disp = np.linalg.norm(warped_centroid - orig_centroid)
                displacements.append(disp)
            mean_disp = np.mean(displacements)
            logger.info(f"Mean ROI displacement (centroid): {mean_disp:.2f} pixels")

            displacement_thresh = 200
            if mean_disp > displacement_thresh:
                logger.warning(f"Displacement exceeds threshold ({mean_disp:.2f} > {displacement_thresh}). Manual adjustment needed!")

            # Draw warped ROI polygons on frame
            for points in warped_rois:
                pts = points.astype(int)
                cv2.polylines(frame, [pts], isClosed=True, color=(0, 0, 255), thickness=2)

            # Also draw original ROIs on reference frame when initializing or for debug
            if self.ref_gray is None:
                for points in self.rois:
                    pts = points.astype(int)
                    cv2.polylines(frame, [pts], isClosed=True, color=(0, 255, 0), thickness=2)


            # Show final frame and write it
            cv2.imshow("Current Frame", frame)
            if self.video_writer is not None:
                self.video_writer.write(frame)

            if cv2.waitKey(1) & 0xFF == ord('q'):
                logger.info("Quit signal received in consumer.")
                self.stop()
                break

            self.frame_queue.task_done()

        if self.video_writer is not None:
            self.video_writer.release()
            logger.info(f"Output video saved: {self.output_path}")
        cv2.destroyAllWindows()
        logger.info("Consumer thread stopped (display closed)")

    def stop(self):
        self.stop_signal = True    

# --- 3. Main Pipeline ---
if __name__ == "__main__":
    FRAME_QUEUE_SIZE = 20
    frame_queue = queue.Queue(maxsize=FRAME_QUEUE_SIZE)
    video_source = "4.mp4"
    output_path = "output.avi"

    producer = VideoCaptureProducer(video_source, frame_queue, max_queue=FRAME_QUEUE_SIZE)
    consumer = FrameProcessorConsumer(frame_queue, output_path)

    producer.start()
    consumer.start()

    try:
        while producer.is_alive() and consumer.is_alive():
            time.sleep(1)
    except KeyboardInterrupt:
        logger.info("Shutting down due to keyboard interrupt.")
        producer.stop()
        consumer.stop()
    finally:
        producer.join()
        consumer.join()
        logger.info("Pipeline shutdown complete.")
