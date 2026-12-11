<script lang="ts">
	import { HeaderImage } from '#lib/components/image/index.js'
	import { Alert } from '#lib/components/alert/index.js'
	import { SITE_NAME } from '#lib/config/constants.js'
</script>

<svelte:head>
	<title>Modeled fish species richness | {SITE_NAME}</title>
</svelte:head>

<HeaderImage
	author="Brandon"
	url="https://unsplash.com/photos/gray-fish-on-water-during-daytime-enPHTN3OPRw"
>
	<enhanced:img src="#images/brandon-enPHTN3OPRw-unsplash.jpg" alt="" />
</HeaderImage>

<div class="page-content">
	<h1>Modeled fish species richness</h1>

	<p class="mt-8">
		Fish species richness metrics were derived from the <a
			href="https://www.sciencebase.gov/catalog/item/687a5eccd4be020457c7b092"
			target="_blank"
			rel="external"
		>
			Fluvial Fish Richness Metrics for Stream Reaches of the NHDPlusV2.1 in the Conterminous United
			States (ver. 1.1, March 2026)
		</a>
		dataset. This dataset aggregates species distribution models for 415 fluvial fish species and includes
		metrics for species richness for migratory and state-listed Species of Greatest Conservation Need
		(SGCN) species groups. Migratory species include potamodromous, catadromous, anadromous, diadromous,
		and amphidromous species as defined within the
		<a
			href="https://www.sciencebase.gov/catalog/item/619d2dbcd34eb622f6951e8a"
			target="_blank"
			rel="external"
		>
			North American Freshwater Migratory Fish Database
		</a>.
		<br /><br />
		We compiled information on species richness for migratory and state-listed SGCN species from this
		dataset by mapping richness metrics from NHDPlusV2 medium resolution flowlines included in the dataset
		to NHDPlusHR high resolution flowlines used in this tool. These data are intended to provide a rough
		measure of the diversity of fish species present on major stream reaches in order to help explore
		and prioritize aquatic barriers that may impact the migration of or habitat for fish species.
	</p>

	<Alert title="Warning" class="mt-8 mb-12 text-lg">
		<p class="text-base mt-2">
			These species richness data should be used with caution due to inherent limitations of the
			underlying data sources and mapping methods. These data aggregate modeled fish species
			distribution models, which include training data, predictors, and assumptions that may over or
			under predict the location of each modeled species. The models represent a subset of the total
			number of fluvial fish species present in the conterminous U.S. and thus inherently
			underrepresent the total number of fish species that may be present for a given stream reach.
			These data are mapped at the medium resolution spatial scale and thus do not measure the
			status of many of the flowlines present in the NHDPlusHR high resolution dataset.
		</p>
	</Alert>

	<h2 class="mt-12">Methods</h2>

	<p class="mt-2">
		The overall goal of the following methods is to find the best matching NHDPlusHR high resolution
		flowline for NHDPlusV2 medium resolution flowlines present in the fish species richness dataset.
	</p>

	<ol class="mt-4">
		<li>
			Fish species richness data were dissolved to contiguous lines with the same richness values
			for total species modeled, total richness, migratory richness, and state-listed SGCN species
			richness.
		</li>
		<li>
			Calculated intersecting pairs between a 100 meter buffer around medium resolution flowlines
			and high resolution flowlines. Any high resolution flowlines where both endpoints were within
			5 meters of the medium resolution flowlines, did not have overlap with a buffer around other
			medium resolution flowlines, and were not canals (identified by NHD FType and name) or network
			loops, were retained as matches.
		</li>
		<li>
			Calculated the amount of overlap between the high resolution flowlines and their associated
			buffer around medium resolution flowlines and aggregated this to calculate the total amount of
			overal of high resolution flowlines and any buffers around medium resolution flowlines.
		</li>
		<li>
			For each high resolution flowline, retained the medium resolution flowline with the highest
			amount of overlap and least amount of overall distance between the medium and high resolution
			flowlines. This reduces combinations where a single high resolution flowline may have had
			multiple candidate medium resolution flowlines available to the pair likely representing the
			best fit.
		</li>
		<li>
			Identifed candidate matches that met any of the following conditions:

			<ul class="mt-2">
				<li>
					&ge;65% overlap between the high resolution flowline and the buffer around the associated
					medium resolution flowline
				</li>
				<li>
					&ge;65% total overlap between the high resolution flowline and all associated buffers
					around medium resolution flowlines
				</li>
				<li>
					the downstream endpoint of the high resolution flowline is within the buffer around the
					medium resolution and has &ge;50% overlap with the buffer
				</li>
				<li>
					&ge;40% overlap between the high resolution flowline and the buffer where at least 500
					meters of their length overlapped with the buffer
				</li>
			</ul>
		</li>
		<li>
			These candidates were analyzed to identify any short segments that are the downstream segments
			of high resolution flowlines (tributaries) that would not otherwise be included. These are
			typically represented as short segments that connect an incoming tributary from the river bank
			to the center line of a larger river. Any short segments &le;150 meters in length and with
			&le;150 meters of overlap with the buffer marked as artificial connectors (FType 558) were
			iteratively removed if they joined to an upstream flowline not included as matches or
			candidate matches using the steps above. The iterative method allowed back-pruning of these
			segments where they formed a chain of short segments that ultimlately joined to a tributary
			that would otherwise not be included. Any candidate matches not removed here were retained as
			matches.
		</li>
		<li>
			Species richness values were joined from matching medium resolution flowlines to their
			matching high resolution flowlines.
		</li>
	</ol>

	<h2 class="mt-12">Caveats</h2>

	<ul class="mt-2">
		<li>
			Richness data are based on aggregating across a set of species distribution models. Data do
			not represent the real location where each species has been observed. There may be multiple
			types of errors present in the species distribution models that cause them to over or
			underrepresent the location of each species, and thus may influence the overall richness
			metrics.
		</li>
		<li>
			Richness data are not available for many lakes and reservoirs. In particular this causes these
			metrics to be unavailable for many dams available in this tool.
		</li>
		<li>
			There are likely errors mapping between medium resolution and high resolution flowlines. The
			above methods were created to reduce these errors. Data were visually inspected and
			quantitatively compared to ensure reasonable alignment between medium resolution and high
			resolution.
		</li>
		<li>
			Artificial paths through lakes, reservoirs, and large rivers differ quite a bit between medium
			resolution and high resolution flowlines, and could not always be matched based on spatial
			proximity.
		</li>
		<li>
			Some paths present in medium resolution flowlines are simply not present in the high
			resolution dataset. The high resolution dataset is not simply a higher-detailed version of
			medium resolution, but instead includes a remapping of the hydrology within the landscape, and
			may produce substantially different paths.
		</li>
	</ul>
</div>
